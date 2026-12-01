# 内蒙古高考一分一段数据分析（2022–2025）

> 采集公开的一分一段数据 → 入库 MySQL → SQL 统计分析 → ECharts 可视化。
> 数据全部来自公开渠道，每条记录可追溯到原始页面。

## 数据

| 项 | 值 |
|---|---|
| 年度 | 2022、2023、2024、2025 |
| 科类 | 10 个（文科/理科/历史类/物理类/两类专项） |
| 记录数 | **4375 条** 分数段记录 |
| 分数范围 | 200–704 分 |
| 来源 | 通辽市教育局（2025）、内蒙古新闻网、阳光高考转载（2022–2024） |

原始 HTML 保留在 `真实数据/` 下，便于复核；`真实数据/nm_gk_score.csv` 是清洗后的统一格式。

**已知局限**

- 2021 年公布的表格是图片，未能解析，故只覆盖四个年度
- 内蒙古 2025 年首年新高考，科类由「文科/理科」改为「历史类/物理类」，跨年同比时需手工对齐，`lag` 按科类名分组会断档
- 一分一段表只给累计人数，本段人数由差分得到（窗口函数 `lag`）

## 目录

```
数据采集与分析/
├── 真实数据/
│   ├── *.html            原始页面（可复核）
│   ├── build_csv.py      解析 HTML → nm_gk_score.csv
│   └── nm_gk_score.csv   统一格式数据（year, category, score, cumulative）
├── 项目代码/
│   ├── app.py            Flask 应用：登录 + SQL 分析页 + /api/summary
│   ├── db/
│   │   ├── init_gk.sql   建库建表语句
│   │   ├── build_load.py CSV → load_gk.sql（含窗口函数更新本段人数）
│   │   ├── analysis.sql  10 条分析 SQL（含 EXPLAIN 对比）
│   │   ├── week2.sql     窗口函数专项练习（三兄弟 / 前 N / 累计 / 环比 / 索引）
│   │   └── run_analysis.py 执行分析并导出 JSON
│   └── templates/        base / login / register / gk 四个页面
└── 实验报告/             课程实验报告 5 份
```

## 复现步骤

```bash
# 1. 安装依赖（只需两个库）
pip install flask pymysql

# 2. 解析原始页面，生成 CSV
python 真实数据/build_csv.py

# 3. 生成入库 SQL 并执行（需 MySQL 8）
python 项目代码/db/build_load.py
mysql -u root -p --default-character-set=utf8mb4 < 项目代码/db/load_gk.sql

# 4. 跑分析，结果导出 JSON（页面本身直接查库，此步可选）
python 项目代码/db/run_analysis.py

# 5. 启动页面
python 项目代码/app.py
# 打开 http://127.0.0.1:5000 ，先注册账号再登录
```

## 表结构

```sql
create table nm_gk_score (
    id          int auto_increment primary key,
    year        smallint    not null,   -- 年份
    category    varchar(20) not null,   -- 科类
    score       smallint    not null,   -- 分数
    cumulative  int         not null,   -- 该分数及以上累计人数
    band_count  int         null,       -- 本段人数（差分计算）
    key idx_year_cat_score (year, category, score)
);
```

## 分析方法与结论

### 1. 各科类考生规模
- **问题**：每年每个科类有多少考生？
- **查询**：`db/analysis.sql` Q1（`group by` + `max(cumulative)`）
- **结论**：2025 年物理类 83716 人、历史类 32644 人；2022–2024 理科稳定在 7.5–8.4 万，文科 2.9 万左右

### 2. 600 分以上占比
- **问题**：高分段占比如何变化？
- **查询**：`db/week2.sql` Q4（`sum() over` 累计 + `max(cumulative) over ()` 作分母）
- **结论**：2025 物理类 6349 人、占 **7.58%**，较 2024 理科 5.16% 高 2.4 个百分点；文科/历史类从 0.33% 升至 4.81%

| 年份 | 科类 | 600+ 人数 | 考生数 | 占比 |
|---|---|---|---|---|
| 2022 | 文科 | 95 | 28551 | 0.33% |
| 2022 | 理科 | 1384 | 74716 | 1.85% |
| 2023 | 文科 | 141 | 28783 | 0.49% |
| 2023 | 理科 | 1729 | 74996 | 2.31% |
| 2024 | 文科 | 279 | 29405 | 0.95% |
| 2024 | 理科 | 4322 | 83803 | 5.16% |
| 2025 | 历史类 | 1570 | 32644 | 4.81% |
| 2025 | 物理类 | 6349 | 83716 | 7.58% |

### 3. 竞争最激烈的分数段
- **问题**：哪个分数段人数最多？
- **查询**：`db/analysis.sql` Q8（`rank()` 按 `band_count` 降序）
- **结论**：峰值都落在本科线附近——2025 物理类 **437 分 372 人**、历史类 428 分 157 人；2022–2024 理科亦然（358 / 367 / 389 分）。说明考生密集分布在批次线上下，而非高分段

### 4. 550 分以上人数年度变化
- **问题**：中高分段人数怎么变？
- **查询**：`db/week2.sql` Q5（`lag()` 求环比）
- **结论**：2022→2024 为 5539 → 6041 → **11150**，2024 年单年增长 85%，与考生规模扩张（7.5 万→8.4 万）和试卷难度下降同时发生

### 5. 索引优化验证
- **问题**：这类查询为什么要建联合索引？
- **查询**：`db/analysis.sql` Q9 与 `db/week2.sql` Q6（`EXPLAIN` 对比）
- **结论**：走索引 `type=range`、扫描 104 行；强制全表 `type=ALL`、扫描 4539 行，**差 44 倍**；去掉最左列 `year` 后索引失效，验证最左前缀原则

## 技术点

- **窗口函数**：`lag` 差分算本段人数与年度环比、`row_number` 取前 N、`dense_rank` 并列排名、`sum() over` 累计占比
- **索引**：`(year, category, score)` 联合索引，`EXPLAIN` 对比走索引与全表扫描，验证最左前缀
- **数据校验**：累计人数须随分数下降单调递增，校验异常 0 行；`sum(band_count) over` 结果与官方 `cumulative` 完全一致
- **可视化**：Flask + ECharts，分析结果由 MySQL 导出 JSON 驱动
