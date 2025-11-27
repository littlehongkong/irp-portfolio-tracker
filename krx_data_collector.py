# krx_data_collector.py
import requests
import datetime
from datetime import timedelta
import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

# Supabase 정보
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# KRX API 요청 함수
def fetch_krx_data(date: str):
    url = 'https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd'
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Origin": "https://data.krx.co.kr",
        "Referer": "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201020101",
        "X-Requested-With": "XMLHttpRequest",
        "Accept-Language": "ko,en-US;q=0.9,en;q=0.8",
    }

    payload = {
        'bld': 'dbms/MDC/STAT/standard/MDCSTAT01501',
        'locale': 'ko_KR',
        'mktId': 'ALL',
        'trdDd': date,
        'share': '1',
        'money': '1',
        'csvxls_isNo': 'false'
    }

    response = requests.post(url, headers=headers, data=payload)
    return response.json()['OutBlock_1']

# Supabase에서 watchlist 조회
def fetch_watchlist():
    response = supabase.table("watchlist").select("symbol,name,target_price,amount,theme,allocation").execute()
    return response.data

# 매매 대상 판별 및 업데이트
def update_trade_plan():
    today = (datetime.datetime.now() - timedelta(days=1)).strftime('%Y%m%d')
    items = fetch_krx_data(today)
    watchlist = fetch_watchlist()

    # KRX snapshot 저장
    snapshot_rows = [
        {
            'date': today,
            'isu_abbrv': item['ISU_ABBRV'],
            'isu_srt_cd': item['ISU_SRT_CD'],
            'close_price': int(item['TDD_CLSPRC'].replace(',', '')),
            'market': item['MKT_NM']
        }
        for item in items
    ]
    supabase.table('krx_snapshot') \
        .upsert(snapshot_rows, on_conflict=None, ignore_duplicates=False) \
        .execute()

    # 매매 계획 작성
    trade_rows = []
    for item in items:
        for plan in watchlist:
            if item['ISU_SRT_CD'] == plan['symbol']:
                close_price = int(item['TDD_CLSPRC'].replace(',', ''))
                qty = plan['amount'] // close_price
                status = '예정' if close_price <= plan['target_price'] else '대기'

                trade_rows.append({
                    'symbol': plan['name'],
                    'qty': qty,
                    'amount': plan['amount'],
                    'status': status,
                    'price': close_price,
                    'date': today,
                    'theme': plan['theme'],
                    'allocation': plan['allocation']
                })

    for row in trade_rows:
        supabase.table('trade_plan').upsert(row, on_conflict=['symbol', 'date']).execute()

if __name__ == '__main__':
    update_trade_plan()
