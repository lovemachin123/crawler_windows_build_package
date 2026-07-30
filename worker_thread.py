import json
import random
import time
from pathlib import Path

import pandas as pd
from PyQt6.QtCore import QThread, pyqtSignal

from module_scraper import fetch_company_details

BASE_DIR = Path(__file__).resolve().parent


class CrawlerWorker(QThread):
    log_signal = pyqtSignal(str)
    progress_signal = pyqtSignal(int)
    finished_signal = pyqtSignal()

    def __init__(self, driver, excel_path, selected_options=None):
        super().__init__()
        self.driver = driver
        self.excel_path = excel_path
        self.selected_options = selected_options or {}
        self.is_running = True
        self.is_paused = False

        with open(BASE_DIR / "settings.json", "r", encoding="utf-8") as f:
            self.settings = json.load(f)

    def clean_dataframe(self, df):
        df = df.dropna(how="all")
        df.columns = df.columns.astype(str).str.strip().str.replace(" ", "")
        if "회사이름" not in df.columns:
            df.rename(columns={df.columns[0]: "회사이름"}, inplace=True)
        if "수집데이터" not in df.columns:
            df["수집데이터"] = None
        df["수집데이터"] = df["수집데이터"].astype(object)
        
        # 필수 수집 컬럼
        for col in ["대표자명", "대표번호", "우편번호", "회사주소", "직원수"]:
            if col not in df.columns:
                df[col] = None
            df[col] = df[col].astype(object)
            
        # 선택 수집 컬럼
        for col, enabled in self.selected_options.items():
            if enabled:
                if col not in df.columns:
                    df[col] = None
                df[col] = df[col].astype(object)
                
        df["회사이름"] = df["회사이름"].fillna("").astype(str).str.strip()
        return df

    def pause_thread(self):
        self.is_paused = True
        self.log_signal.emit("[*] 작업을 일시 정지합니다.")

    def resume_thread(self):
        self.is_paused = False
        self.log_signal.emit("[*] 작업을 재개합니다.")

    def stop_thread(self):
        self.is_running = False
        self.log_signal.emit("[*] 작업 중단이 요청되었습니다. 안전하게 종료를 준비합니다.")

    def safe_save_excel(self, df):
        while True:
            try:
                df.to_excel(self.excel_path, index=False)
                break
            except PermissionError:
                self.log_signal.emit(
                    "[경고] 엑셀 파일이 열려있습니다. 닫아주세요. 5초 후 다시 저장을 시도합니다."
                )
                time.sleep(5)

    def run(self):
        df = None
        try:
            self.log_signal.emit("[*] 데이터 전처리 파이프라인 가동 중...")
            raw_df = pd.read_excel(self.excel_path)
            df = self.clean_dataframe(raw_df)
            total_rows = len(df)

            for index, row in df.iterrows():
                if not self.is_running:
                    break
                while self.is_paused:
                    time.sleep(1)

                company_name = row["회사이름"]
                
                # 모든 수집 컬럼이 이미 채워져 있는지 확인
                cols_to_check = ["대표자명", "대표번호", "우편번호", "회사주소", "직원수"] + [
                    col for col, enabled in self.selected_options.items() if enabled
                ]
                is_collected = all(
                    pd.notna(row.get(col)) and str(row.get(col)).strip() != ""
                    for col in cols_to_check
                )
                
                if not company_name or is_collected:
                    self.progress_signal.emit(int(((index + 1) / total_rows) * 100))
                    continue

                self.log_signal.emit(f"-> [{company_name}] 타겟 탐색 중...")

                details = None
                for _ in range(3):
                    details = fetch_company_details(
                        self.driver,
                        company_name,
                        self.selected_options
                    )
                    if details and any(details.values()):
                        break
                    time.sleep(1.0)

                if details and any(details.values()):
                    for col in cols_to_check:
                        if details.get(col):
                            df.at[index, col] = details[col]
                    df.at[index, "수집데이터"] = details.get("대표자명") or "수집완료"
                    self.log_signal.emit("   [성공] 데이터 적재 완료")
                else:
                    self.log_signal.emit("   [실패] 타겟 식별 불가 (최대 재시도 초과)")

                time.sleep(
                    random.uniform(
                        self.settings["delays"]["min"],
                        self.settings["delays"]["max"],
                    )
                )
                self.progress_signal.emit(int(((index + 1) / total_rows) * 100))

                if (index + 1) % 20 == 0:
                    self.safe_save_excel(df)
                    self.log_signal.emit(f"[*] Checkpoint: {index + 1}개 중간 저장 완료")

        except Exception as e:
            self.log_signal.emit(f"[Critical Error] {e}")
        finally:
            if df is not None:
                self.safe_save_excel(df)
            self.finished_signal.emit()
