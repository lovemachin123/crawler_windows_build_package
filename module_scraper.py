import os
import random
import re
import time
from urllib.parse import quote_plus

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager


def init_driver():
    """스텔스 모드가 적용된 브라우저 세션을 초기화합니다."""
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument("--disable-blink-features=AutomationControlled")

    # snap Chromium 지원
    snap_chromium_path = "/snap/bin/chromium"
    snap_chromedriver_path = "/snap/chromium/current/usr/lib/chromium-browser/chromedriver"

    if os.path.exists(snap_chromium_path) and os.path.exists(snap_chromedriver_path):
        # custom TMPDIR 설정 (Snap sandboxing 우회용)
        base_dir = os.path.dirname(os.path.abspath(__file__))
        custom_tmp = os.path.join(base_dir, "tmp")
        os.makedirs(custom_tmp, exist_ok=True)
        os.environ["TMPDIR"] = custom_tmp

        options.binary_location = snap_chromium_path
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        user_data_dir = os.path.join(custom_tmp, "chrome-profile")
        os.makedirs(user_data_dir, exist_ok=True)
        options.add_argument(f"--user-data-dir={user_data_dir}")

        service = Service(executable_path=snap_chromedriver_path)
    else:
        service = Service(ChromeDriverManager().install())

    driver = webdriver.Chrome(
        service=service,
        options=options,
    )
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        },
    )
    return driver


def normalize_company_name(name):
    """(주), 주식회사 등의 불용어를 제거하여 검색 정확도를 높입니다."""
    return re.sub(r"\(주\)|주식회사|\[주\]|주\)", "", str(name)).strip()


def fetch_target_data(driver, raw_company_name, selectors):
    """지정된 선택자를 이용하여 데이터를 추출합니다."""
    company_name = normalize_company_name(raw_company_name)
    try:
        wait = WebDriverWait(driver, 10)

        if selectors.get("search_url"):
            search_url = selectors["search_url"].format(query=quote_plus(company_name))
            driver.get(search_url)
            time.sleep(random.uniform(1.0, 2.0))

            article_links = driver.find_elements(By.CSS_SELECTOR, "a[href*='/article/']")
            for link in article_links:
                text = link.text.strip()
                if text:
                    return text

            result_element = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, selectors["result_class"]))
            )
            return result_element.text

        search_box = wait.until(
            EC.presence_of_element_located((By.ID, selectors["search_box"]))
        )
        search_box.clear()

        for char in company_name:
            search_box.send_keys(char)
            time.sleep(random.uniform(0.02, 0.08))

        search_btn = driver.find_element(By.ID, selectors["search_btn"])
        search_btn.click()

        time.sleep(random.uniform(1.0, 2.0))
        result_element = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, selectors["result_class"]))
        )

        return result_element.text
    except Exception:
        return None


def parse_bizno_detail(html):
    table_match = re.search(r'<table.*?</table>', html, re.DOTALL)
    if not table_match:
        return {}
    
    table_html = table_match.group(0)
    rows = re.findall(r'<tr>(.*?)</tr>', table_html, re.DOTALL)
    data = {}
    for row in rows:
        th_match = re.search(r'<th[^>]*>(.*?)</th>', row, re.DOTALL)
        td_match = re.search(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
        if th_match and td_match:
            label = re.sub('<[^<]+?>', '', th_match.group(1)).strip()
            value = re.sub('<[^<]+?>', '', td_match.group(1)).strip()
            value = re.sub(r'\s+', ' ', value)
            if label and value:
                data[label] = value
                
    text = re.sub('<[^<]+?>', '', table_html)
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    for i, line in enumerate(lines):
        for label in ['대표자명', '전화번호', '우편번호', '회사주소']:
            if line == label and i + 1 < len(lines):
                val = lines[i+1].strip()
                if label not in data or not data[label]:
                    data[label] = val
                    
    desc_match = re.search(r'<meta\s+name="description"\s+content="(.*?)"', html, re.DOTALL)
    if desc_match:
        desc_content = desc_match.group(1)
        for field, label in [('대표자명', '대표자명'), ('전화번호', '전화번호'), ('회사주소', '회사주소')]:
            m = re.search(rf'{field}\s*:\s*([^:]+?)(?=\s+\w+\s*:|$)', desc_content)
            if m:
                val = m.group(1).strip()
                if label not in data or not data[label]:
                    data[label] = val
                    
    return data


def extract_from_google(driver, query, field_type, company_name):
    from urllib.parse import quote_plus
    
    url = "https://www.google.com/search?q=" + quote_plus(query)
    try:
        driver.get(url)
        time.sleep(2)
        body_text = driver.find_element(By.TAG_NAME, "body").text
    except Exception:
        return None
        
    STOP_WORDS = {
        '로그인', '검색', '서비스', '카카오', '네이버', '삼성', '회사', '기업', '정보', 
        '구글', '위키', '블로그', '뉴스', '더보기', '이미지', '주소', '전화', '팩스', 
        '대표자', '대표', '이메일', '가입', '회원', '고객', '설정', '도움말', '알림',
        '쇼핑', '지도', '도서', '금융', '전체', '동영상', '학술', '특허', '비즈니스',
        '임기', '직원', '직급', '선택', '결과', '내용', '사이트', '바로가기', '링크',
        '나무위키', '위키백과', '사람인', '잡코리아', '워크넷'
    }
    
    if field_type == 'representative':
        patterns = [
            rf'{company_name}\s+대표자\s+([가-힣]{{2,4}}(?:\s*/\s*[가-힣]{{2,4}})?)',
            rf'{company_name}\s+대표이사\s+([가-힣]{{2,4}}(?:\s*/\s*[가-힣]{{2,4}})?)',
            r'대표자명\s*[:\.]?\s*([가-힣]{2,4}(?:\s*/\s*[가-힣]{2,4})?)',
            r'대표자\s*[:\.]?\s*([가-힣]{2,4}(?:\s*/\s*[가-힣]{2,4})?)',
            r'대표이사\s*[:\.]?\s*([가-힣]{2,4}(?:\s*/\s*[가-힣]{2,4})?)',
            r'대표\s*[:\.]?\s*([가-힣]{2,4}(?:\s*/\s*[가-힣]{2,4})?)',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, body_text)
            for m in matches:
                m = m.strip()
                if m and len(m) <= 15 and m not in STOP_WORDS:
                    if not any(sw in m for sw in STOP_WORDS):
                        if not m.endswith(('의', '은', '는', '이', '가', '을', '를', '과', '와', '로', '에', '고', '면')):
                            return m
        return None
        
    elif field_type == 'phone':
        patterns = [
            r'대표번호\s*[:\.]?\s*(\d{2,4}-\d{3,4}-\d{4})',
            r'전화번호\s*[:\.]?\s*(\d{2,4}-\d{3,4}-\d{4})',
            r'고객센터\s*[:\.]?\s*(\d{2,4}-\d{3,4}-\d{4})',
            r'(\d{2,4}-\d{3,4}-\d{4})',
            r'(\d{4}-\d{4})',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, body_text)
            for m in matches:
                m = m.strip()
                if m and m != '0000-0000':
                    return m
        return None
        
    elif field_type == 'zipcode':
        patterns = [
            r'우편번호\s*[:\.]?\s*(\d{5})',
            r'[\(\[\s](\d{5})[\)\]\s]\s*(?:서울|경기|인천|강원|충북|충남|전북|전남|경북|경남|제주|부산|대구|광주|대전|울산|세종)',
            r'\b(\d{5})\b'
        ]
        for pattern in patterns:
            matches = re.findall(pattern, body_text)
            for m in matches:
                m = m.strip()
                if m.isdigit() and len(m) == 5:
                    return m
        return None
        
    elif field_type == 'address':
        patterns = [
            r'주소\s*[:\.]?\s*([가-힣\w\s\d\-]+\s+(?:동|읍|면|길|로)\s*\d*[가-힣\w\s\d\-\(\)]*)',
            r'([가-힣]+\s+(?:시|도)\s+[가-힣\w\s\d\-]+(?:구|군|시)\s+[가-힣\w\s\d\-]+(?:동|읍|면|길|로)\s*\d*[가-힣\w\s\d\-\(\)]*)'
        ]
        for pattern in patterns:
            matches = re.findall(pattern, body_text)
            for m in matches:
                m = m.strip()
                if len(m) > 10 and any(keyword in m for keyword in ['시', '도', '구', '군', '로', '길']):
                    if not any(sw in m for sw in ['로그인', '위키', '나무위키', '사람인']):
                        return m
        return None

    elif field_type == 'employee_count':
        patterns = [
            r'종업원수\s*[:\.]?\s*([0-9,]+\s*명)',
            r'직원수\s*[:\.]?\s*([0-9,]+\s*명)',
            r'임직원수\s*[:\.]?\s*([0-9,]+\s*명)',
            r'([0-9,]+\s*명)',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, body_text)
            for m in matches:
                m = m.strip()
                if m:
                    return m
        return None

    elif field_type == 'revenue':
        patterns = [
            r'매출액?\s*[:\.]?\s*(\d{1,4}(?:\.\d+)?\s*(?:조|억|천만|백만)?원)',
            r'매출액?\s*([0-9,]+\s*(?:조|억|천만|백만)?원)',
            r'([0-9,]+조\s*[0-9,]+\s*억원)',
            r'([0-9,]+\s*억원)',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, body_text)
            for m in matches:
                m = m.strip()
                if m and len(m) > 2:
                    return m
        return None

    elif field_type == 'net_income':
        patterns = [
            r'당기순이익?\s*[:\.]?\s*(\d{1,4}(?:\.\d+)?\s*(?:조|억|천만|백만)?원)',
            r'순이익?\s*[:\.]?\s*(\d{1,4}(?:\.\d+)?\s*(?:조|억|천만|백만)?원)',
            r'순이익?\s*([0-9,]+\s*(?:조|억|천만|백만)?원)',
            r'당기순이익?\s*([0-9,]+\s*(?:조|억|천만|백만)?원)',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, body_text)
            for m in matches:
                m = m.strip()
                if m and len(m) > 2:
                    return m
        return None
        
    return None


def fetch_company_details(driver, raw_company_name, selected_options=None):
    import requests
    from urllib.parse import quote_plus
    
    company_name = normalize_company_name(raw_company_name)
    
    # Initialize dictionary for required + optional fields
    data = {
        '대표자명': None,
        '대표번호': None,
        '우편번호': None,
        '회사주소': None,
        '직원수': None
    }
    
    if selected_options:
        for col, enabled in selected_options.items():
            if enabled:
                data[col] = None
                
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }
    
    # 1. Try fast requests scraping on bizno.net
    try:
        search_url = f"https://www.bizno.net/?query={quote_plus(company_name)}"
        r = requests.get(search_url, headers=headers, timeout=10)
        r.encoding = 'utf-8'
        
        article_match = re.search(r'/article/(\d+)', r.text)
        if article_match:
            detail_url = f"https://bizno.net/article/{article_match.group(1)}"
            rd = requests.get(detail_url, headers=headers, timeout=10)
            rd.encoding = 'utf-8'
            parsed = parse_bizno_detail(rd.text)
            if parsed:
                data['대표자명'] = parsed.get('대표자명')
                data['대표번호'] = parsed.get('전화번호')
                data['우편번호'] = parsed.get('우편번호')
                data['회사주소'] = parsed.get('회사주소')
                data['직원수'] = parsed.get('종업원수')
                
                # Optional fields from bizno.net
                if '회사규모' in data:
                    data['회사규모'] = parsed.get('기업규모')
                if '홈페이지' in data:
                    data['홈페이지'] = parsed.get('홈페이지')
                if '사업내용' in data:
                    category = parsed.get('국세청산업분류') or ''
                    product = parsed.get('주요제품') or ''
                    sector = parsed.get('업태/종목') or ''
                    details = []
                    if product: details.append(f"주요제품: {product}")
                    if sector: details.append(f"업종: {sector[:100]}")
                    if category: details.append(f"분류: {category[:100]}")
                    data['사업내용'] = " | ".join(details) if details else None
    except Exception as e:
        print(f"[Requests Scraper Error] {e}")
        
    # 2. Try Selenium scraping on bizno.net if data is incomplete
    is_incomplete = not all(data.values())
    if is_incomplete and driver:
        try:
            search_url = f"https://www.bizno.net/?query={quote_plus(company_name)}"
            driver.get(search_url)
            time.sleep(2)
            
            links = driver.find_elements(By.CSS_SELECTOR, "a[href*='/article/']")
            if links:
                detail_url = links[0].get_attribute("href")
                driver.get(detail_url)
                time.sleep(2)
                
                body_html = driver.page_source
                parsed = parse_bizno_detail(body_html)
                if parsed:
                    if not data['대표자명']: data['대표자명'] = parsed.get('대표자명')
                    if not data['대표번호']: data['대표번호'] = parsed.get('전화번호')
                    if not data['우편번호']: data['우편번호'] = parsed.get('우편번호')
                    if not data['회사주소']: data['회사주소'] = parsed.get('회사주소')
                    if not data['직원수']: data['직원수'] = parsed.get('종업원수')
                    
                    if '회사규모' in data and not data['회사규모']:
                        data['회사규모'] = parsed.get('기업규모')
                    if '홈페이지' in data and not data['홈페이지']:
                        data['홈페이지'] = parsed.get('홈페이지')
                    if '사업내용' in data and not data['사업내용']:
                        category = parsed.get('국세청산업분류') or ''
                        product = parsed.get('주요제품') or ''
                        sector = parsed.get('업태/종목') or ''
                        details = []
                        if product: details.append(f"주요제품: {product}")
                        if sector: details.append(f"업종: {sector[:100]}")
                        if category: details.append(f"분류: {category[:100]}")
                        data['사업내용'] = " | ".join(details) if details else None
        except Exception as e:
            print(f"[Selenium Scraper Error] {e}")
            
    # 3. Google search fallback for missing fields
    google_mappings = [
        ('대표자명', 'representative', '대표자명'),
        ('대표번호', 'phone', '대표번호 전화번호'),
        ('우편번호', 'zipcode', '우편번호'),
        ('회사주소', 'address', '주소 회사주소'),
        ('직원수', 'employee_count', '직원수 종업원수')
    ]
    
    # Optional google queries
    if '회사규모' in data:
        google_mappings.append(('회사규모', 'representative', '기업규모 회사규모'))
    if '홈페이지' in data:
        google_mappings.append(('홈페이지', 'address', '홈페이지 사이트'))
    if '사업내용' in data:
        google_mappings.append(('사업내용', 'address', '사업내용 주요제품'))
    if '매출' in data:
        google_mappings.append(('매출', 'revenue', '매출액 연매출'))
    if '순수익' in data:
        google_mappings.append(('순수익', 'net_income', '당기순이익 순이익'))
        
    for field_name, field_type, google_query_suffix in google_mappings:
        if not data.get(field_name) and driver:
            try:
                query = f"{company_name} {google_query_suffix}"
                val = extract_from_google(driver, query, field_type, company_name)
                if val:
                    data[field_name] = val
                    print(f"[Google Fallback] Found {field_name} for '{company_name}': {val}")
            except Exception as e:
                print(f"[Google Fallback Error] {e}")
                
    return data
