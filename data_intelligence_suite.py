import sys
import json
from pathlib import Path
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLineEdit, QLabel, 
                             QFileDialog, QTextEdit, QProgressBar, QDialog, QMessageBox, QCheckBox)
from PyQt6.QtCore import QSettings
import qdarktheme

from module_scraper import init_driver
from worker_thread import CrawlerWorker
from utils_logger import setup_logger

BASE_DIR = Path(__file__).resolve().parent

class LoginDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("프로그램 인증")
        self.resize(320, 150)
        layout = QVBoxLayout(self)
        
        self.label = QLabel("프로그램을 실행하려면 비밀번호를 입력하세요.")
        self.pw_input = QLineEdit()
        self.pw_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_login = QPushButton("인증 및 실행")
        self.btn_login.clicked.connect(self.check_auth)
        
        layout.addWidget(self.label)
        layout.addWidget(self.pw_input)
        layout.addWidget(self.btn_login)

    def check_auth(self):
        pw = self.pw_input.text().strip()
        
        # 1. 관리자 모드
        if pw == "4652":
            QMessageBox.information(self, "인증 성공", "[관리자 권한] 모든 기능이 해제되었습니다.")
            self.accept()
            
        # 2. 체험판 모드
        elif pw == "0096":
            settings = QSettings("Globalsoft", "DataIntelligenceSuite")
            count = settings.value("trial_count", 0, type=int)
            
            if count >= 3:
                QMessageBox.warning(self, "라이선스 만료", 
                                    "체험판 사용 횟수(3회)를 모두 소진하였습니다.\n추가 사용을 원하시면 정식 버전을 결제해 주세요.")
                self.reject()
            else:
                settings.setValue("trial_count", count + 1)
                QMessageBox.information(self, "체험판 실행", 
                                        f"체험판 모드로 실행합니다.\n(남은 실행 가능 횟수: {2 - count}회)")
                self.accept()
                
        # 3. 비밀번호 오류
        else:
            QMessageBox.warning(self, "인증 실패", "비밀번호가 일치하지 않습니다.")

class EnterpriseDashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.logger = setup_logger()
        self.setWindowTitle("Data Intelligence Suite (Enterprise Ed.)")
        self.resize(850, 600)
        self.driver = None
        self.worker = None
        
        with open(BASE_DIR / "settings.json", "r", encoding="utf-8") as f:
            self.settings = json.load(f)
            
        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        file_layout = QHBoxLayout()
        self.file_input = QLineEdit()
        self.file_input.setPlaceholderText("작업할 엑셀 파일을 선택하세요...")
        self.file_input.setReadOnly(True)
        file_btn = QPushButton("엑셀 로드")
        file_btn.clicked.connect(self.load_excel)
        file_layout.addWidget(QLabel("데이터 소스:"))
        file_layout.addWidget(self.file_input)
        file_layout.addWidget(file_btn)
        layout.addLayout(file_layout)

        btn_layout = QHBoxLayout()
        self.btn_browser = QPushButton("1. 보안 브라우저 가동")
        self.btn_browser.clicked.connect(self.open_browser)
        self.btn_start = QPushButton("2. 자동화 시작")
        self.btn_start.clicked.connect(self.start_task)
        self.btn_pause = QPushButton("일시정지 / 재개")
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.btn_stop = QPushButton("긴급 중단")
        self.btn_stop.clicked.connect(self.stop_task)
        
        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(False)
        self.btn_stop.setEnabled(False)

        btn_layout.addWidget(self.btn_browser)
        btn_layout.addWidget(self.btn_start)
        btn_layout.addWidget(self.btn_pause)
        btn_layout.addWidget(self.btn_stop)
        layout.addLayout(btn_layout)

        options_layout = QHBoxLayout()
        self.chk_size = QCheckBox("회사규모")
        self.chk_business = QCheckBox("사업내용")
        self.chk_revenue = QCheckBox("매출")
        self.chk_net_income = QCheckBox("순수익")
        self.chk_homepage = QCheckBox("홈페이지")
        
        options_layout.addWidget(QLabel("추가 수집 항목 (체크 시 수집):"))
        options_layout.addWidget(self.chk_size)
        options_layout.addWidget(self.chk_business)
        options_layout.addWidget(self.chk_revenue)
        options_layout.addWidget(self.chk_net_income)
        options_layout.addWidget(self.chk_homepage)
        layout.addLayout(options_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        self.log_console = QTextEdit()
        self.log_console.setReadOnly(True)
        layout.addWidget(QLabel("시스템 상태 및 분석 로그:"))
        layout.addWidget(self.log_console)

    def write_log(self, message):
        self.log_console.append(message)
        self.logger.info(message)

    def load_excel(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "엑셀 파일 선택", "", "Excel Files (*.xlsx *.xls)")
        if file_path:
            self.file_input.setText(file_path)
            self.write_log(f"[System] 데이터 로드 완료: {file_path}")

    def open_browser(self):
        self.write_log("[System] 안티 봇 기능이 탑재된 보안 브라우저를 초기화합니다...")
        try:
            self.driver = init_driver()
            target_url = self.settings["target_url"]
            self.write_log(f"[System] 접속 대상: {target_url}")
            self.driver.get(target_url)
            if self.driver.current_url.startswith("data:"):
                self.write_log("[System] 빈 페이지가 감지되어 대상 사이트로 재접속합니다...")
                self.driver.get(target_url)
            self.write_log(f"[System] 현재 브라우저 주소: {self.driver.current_url}")
            self.write_log("[System] 브라우저 실행 완료. 수동 로그인이 필요한 경우 진행 후 '자동화 시작'을 누르세요.")
            self.btn_start.setEnabled(True)
        except Exception as e:
            self.write_log(f"[Error] 브라우저 실행 실패: {e}")

    def start_task(self):
        excel_path = self.file_input.text()
        if not excel_path or not self.driver:
            return

        self.btn_browser.setEnabled(False)
        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(True)
        self.btn_stop.setEnabled(True)

        selected_options = {
            '회사규모': self.chk_size.isChecked(),
            '사업내용': self.chk_business.isChecked(),
            '매출': self.chk_revenue.isChecked(),
            '순수익': self.chk_net_income.isChecked(),
            '홈페이지': self.chk_homepage.isChecked()
        }
        self.worker = CrawlerWorker(self.driver, excel_path, selected_options)
        self.worker.log_signal.connect(self.write_log)
        self.worker.progress_signal.connect(self.progress_bar.setValue)
        self.worker.finished_signal.connect(self.task_finished)
        self.worker.start()

    def toggle_pause(self):
        if not self.worker: return
        if self.worker.is_paused:
            self.worker.resume_thread()
        else:
            self.worker.pause_thread()

    def stop_task(self):
        if self.worker:
            self.worker.stop_thread()
            self.btn_pause.setEnabled(False)

    def task_finished(self):
        self.progress_bar.setValue(100)
        self.btn_browser.setEnabled(True)
        self.btn_pause.setEnabled(False)
        self.btn_stop.setEnabled(False)
        self.write_log(f"\n[System] 크롤링 작업이 안전하게 완료되었습니다.")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(qdarktheme.load_stylesheet("dark"))
    
    # 인증 다이얼로그 호출
    login = LoginDialog()
    if login.exec() == QDialog.DialogCode.Accepted:
        # 인증 성공 시에만 메인 대시보드 로드
        window = EnterpriseDashboard()
        window.show()
        sys.exit(app.exec())
    else:
        # 인증 실패 또는 팝업 종료 시 프로그램 즉시 종료
        sys.exit(0)
