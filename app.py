"""FinCalc Studio | Streamlit entry point. No API key required."""
import calendar
import io
import math
from datetime import date, datetime, timedelta, timezone
import urllib.request
import json

import numpy_financial as nf
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---------- Financial engine (separate from the interface) ----------
def balance(p, r, t, m=12, compound=True):
    if not compound:
        return p * (1 + r * t)
    q = t * m
    n = math.floor(q + 1e-10)
    fraction = max(0.0, q - n)
    return p * math.exp(n * math.log1p(r / m)) * (1 + r / m * fraction)


def add_term(start, amount, unit):
    if unit == 'Ngày':
        return start + timedelta(days=amount)
    idx = start.year * 12 + start.month - 1 + amount * (12 if unit == 'Năm' else 1)
    year, month0 = divmod(idx, 12)
    month = month0 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def loan_schedule(p, annual, n, method):
    r = annual / 12
    payment = p / n if r == 0 else p * r / (-math.expm1(-n * math.log1p(r)))
    remaining = p
    rows = []
    log_growth = math.log1p(r)
    for i in range(1, n + 1):
        interest = remaining * r
        if method == 'Gốc cố định' or r == 0:
            principal = p / n
            remaining = p * (n-i) / n
        else:
            # Closed form avoids subtracting almost equal values on long loans.
            principal = payment * math.exp(-(n-i+1)*log_growth)
            remaining = payment * (-math.expm1(-(n-i)*log_growth)) / r
        rows.append((i, principal, interest, principal + interest, remaining))
    return pd.DataFrame(rows, columns=['Tháng', 'Tiền gốc', 'Tiền lãi', 'Trả hằng tháng', 'Dư nợ cuối kỳ'])


def convert_fx(amount, rate, fee_pct):
    gross = amount * rate
    fee = gross * fee_pct / 100
    return gross, fee, gross - fee


def deposit_table(p, r, t, m, compound):
    # Preserve exact ending balance and avoid huge tables for daily capitalization.
    q = t * m
    n = math.floor(q + 1e-10)
    if n <= 120:
        times = [i / m for i in range(n + 1)]
    else:
        times = [round(i * n / 120) / m for i in range(121)]
    if not math.isclose(times[-1], t, rel_tol=0, abs_tol=1e-10):
        times.append(t)
    else:
        times[-1] = t
    return pd.DataFrame([(x, balance(p, r, x, m, compound)-p, balance(p, r, x, m, compound), balance(p, r, x, m, False)) for x in times], columns=['Thời gian (năm)', 'Lãi lũy kế', 'Số dư', 'Lãi đơn đối chiếu'])


CURRENCIES = {'VND':'Việt Nam đồng','USD':'Đô la Mỹ','EUR':'Euro','JPY':'Yên Nhật','GBP':'Bảng Anh','AUD':'Đô la Úc','CAD':'Đô la Canada','CHF':'Franc Thụy Sĩ','SGD':'Đô la Singapore','KRW':'Won Hàn Quốc','CNY':'Nhân dân tệ','THB':'Baht Thái','HKD':'Đô la Hồng Kông','TWD':'Đài tệ','MYR':'Ringgit Malaysia','IDR':'Rupiah Indonesia','PHP':'Peso Philippines','NZD':'Đô la New Zealand','INR':'Rupee Ấn Độ'}
TEAL = '#53e3c0'
BLUE = '#78aaff'
GOLD = '#f4c479'


def vn(n, digits=0):
    if not math.isfinite(float(n)):
        return '—'
    return f'{n:,.{digits}f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def money(n):
    return vn(n) + ' ₫'


def percent(n):
    return vn(n * 100, 2) + '%'


def figure_style(fig, ytitle='VND', height=340):
    fig.update_layout(template='plotly_dark', paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', height=height, margin=dict(l=12,r=12,t=18,b=12), font=dict(color='#d7e7f5',family='Arial'), legend=dict(orientation='h',yanchor='bottom',y=1.02,x=0), hovermode='x unified', separators=',.')
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(title=ytitle, gridcolor='rgba(140,175,202,.13)', zeroline=False, separatethousands=True)
