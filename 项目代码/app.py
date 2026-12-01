# -*- coding: utf-8 -*-
"""内蒙古高考一分一段分析 —— Flask 应用（真实数据版）

只保留三件事：账号登录、SQL 分析页面、分析结果导出。
数据采集/清洗由 db/ 目录下的脚本完成，页面不再做模拟数据演示。

运行：
    pip install flask pymysql
    python app.py
    浏览器打开 http://127.0.0.1:5000 （首次需注册账号）
"""
import hashlib
import json
import os

import pymysql
from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   session, url_for)

app = Flask(__name__)
app.secret_key = 'gaokao-analysis-secret-key'

DATA_DIR = 'data'
USERS_FILE = os.path.join(DATA_DIR, 'users.json')
os.makedirs(DATA_DIR, exist_ok=True)

# MySQL 连接（数据库由 db/build_load.py 生成的 SQL 建立）
MYSQL_CONF = dict(host='127.0.0.1', port=3306, user='root', password='258790',
                  database='gaokao', charset='utf8mb4',
                  cursorclass=pymysql.cursors.DictCursor)


# ---------------- 账号 ----------------
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_users(users):
    with open(USERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(users, f, ensure_ascii=False, indent=2)


# ---------------- 分析 SQL ----------------
SQL_SCALE = """
    select year, category, max(cumulative) as total_exam, min(score) as min_score,
           max(score) as max_score, count(*) as bands
    from nm_gk_score group by year, category order by year, category
"""
SQL_600 = """
    select year, category,
           sum(case when score >= 600 then band_count else 0 end) as above_600,
           max(cumulative) as total_exam,
           round(100.0 * sum(case when score >= 600 then band_count else 0 end)
                 / max(cumulative), 2) as pct
    from nm_gk_score
    where category in ('文科','理科','历史类','物理类')
    group by year, category order by year, category
"""
SQL_DIST = """
    select floor(score / 50) * 50 as band_start, sum(band_count) as students
    from nm_gk_score where year = 2025 and category = '物理类'
    group by band_start order by band_start
"""
SQL_HOT = """
    select year, category, score, band_count from (
        select year, category, score, band_count,
               rank() over (partition by year, category order by band_count desc) as rk
        from nm_gk_score
    ) t where rk = 1 order by year, category
"""
# 600 分以上占比趋势：2025 年科类改名（文科→历史类、理科→物理类），
# 先映射成「文史 / 理工」统一口径，再按年聚合，否则折线会断档
SQL_TREND = """
    select
        case when category in ('文科','历史类') then '文史'
             when category in ('理科','物理类') then '理工' end as track,
        year,
        round(100.0 * sum(case when score >= 600 then band_count else 0 end)
              / max(cumulative), 2) as pct_600
    from nm_gk_score
    where category in ('文科','历史类','理科','物理类')
    group by track, year
    order by track, year
"""


# ---------------- 路由 ----------------
@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    return redirect(url_for('gk_analysis'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        users = load_users()
        if username in users and users[username] == hash_password(password):
            session['username'] = username
            flash('登录成功', 'success')
            return redirect(url_for('gk_analysis'))
        flash('用户名或密码错误', 'danger')
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm = request.form['confirm_password']
        if password != confirm:
            flash('两次输入的密码不一致', 'danger')
            return redirect(url_for('register'))
        users = load_users()
        if username in users:
            flash('用户名已存在', 'danger')
            return redirect(url_for('register'))
        users[username] = hash_password(password)
        save_users(users)
        flash('注册成功，请登录', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('已退出登录', 'info')
    return redirect(url_for('login'))


@app.route('/gk')
def gk_analysis():
    if 'username' not in session:
        return redirect(url_for('login'))
    try:
        conn = pymysql.connect(**MYSQL_CONF)
    except Exception as e:  # noqa: BLE001
        flash('MySQL 连接失败：%s（请先执行 db/load_gk.sql 导入数据）' % e, 'danger')
        return redirect(url_for('logout'))

    try:
        with conn.cursor() as cur:
            def q(sql):
                cur.execute(sql)
                return cur.fetchall()
            scale = q(SQL_SCALE)
            ratio600 = q(SQL_600)
            dist = q(SQL_DIST)
            hot = q(SQL_HOT)
            trend = q(SQL_TREND)
            cur.execute("select count(*) as n, min(year) as y1, max(year) as y2 from nm_gk_score")
            summary = cur.fetchone()
    finally:
        conn.close()

    return render_template('gk.html', scale=scale, ratio600=ratio600,
                           dist=dist, hot=hot, trend=trend, summary=summary)


@app.route('/api/summary')
def api_summary():
    """给前端/外部调用的小接口：返回入库概况。"""
    try:
        conn = pymysql.connect(**MYSQL_CONF)
    except Exception as e:  # noqa: BLE001
        return jsonify({"code": 1, "msg": str(e)}), 500
    try:
        with conn.cursor() as cur:
            cur.execute("select count(*) as n, min(year) as y1, max(year) as y2 from nm_gk_score")
            row = cur.fetchone()
    finally:
        conn.close()
    return jsonify({"code": 0, "data": row})


if __name__ == '__main__':
    app.run(debug=True)
