-- ============================================================
-- 第二周练习：窗口函数 + 索引
-- 数据表：gaokao.nm_gk_score（内蒙古高考一分一段，2022–2025，4375 行）
-- 每条均可独立执行；结果行数/数值已核对
-- ============================================================
use gaokao;

-- Q1 三种排名函数的区别：观察并列值时 rn / rk / dr 的表现
--     期望：band_count 相同时，rn 不同号、rk 同号且跳号、dr 同号且不跳号
select score, band_count,
       row_number() over (order by band_count desc) as rn,
       rank()       over (order by band_count desc) as rk,
       dense_rank() over (order by band_count desc) as dr
from nm_gk_score
where year = 2025 and category = '物理类'
order by band_count desc
limit 15;

-- Q2 每组取前 N：2025 年各科类分数最高的前 3 个分数档
--     期望：4 个科类 × 3 = 12 行
select year, category, score, band_count, rk
from (
    select year, category, score, band_count,
           dense_rank() over (partition by category order by score desc) as rk
    from nm_gk_score
    where year = 2025
) t
where t.rk <= 3
order by year, category, rk;

-- Q3 累计人数复算校验：用 sum() over 从头累加，应与官方 cumulative 完全相同
--     用途：验证"本段人数差分为正确值"，为数据质量提供依据
select score, band_count,
       sum(band_count) over (order by score desc) as calc_cum,
       cumulative
from nm_gk_score
where year = 2025 and category = '物理类'
order by score desc
limit 10;

-- Q4 600 分以上累计占比（2025 物理类）
--     关键：max(cumulative) over () 是窗口函数而非聚合，行数不变
--     期望：600 分那行 pct = 7.58
select score, cum,
       round(100.0 * cum / total, 2) as pct
from (
    select score,
           sum(band_count) over (order by score desc) as cum,
           max(cumulative) over () as total
    from nm_gk_score
    where year = 2025 and category = '物理类'
) t
where score >= 600
order by score desc;

-- Q5 550 分以上人数的年度环比（lag）
--     注意：2025 年科类改名为「物理类」，按 category 分组会断档，故此处只看理科
--     期望：2022 的 prev 为 NULL，2023 +502，2024 +5109
select year, cumulative,
       lag(cumulative) over (order by year) as prev_cum,
       cumulative - lag(cumulative) over (order by year) as diff
from nm_gk_score
where category = '理科' and score = 550
order by year;

-- ============================================================
-- Q6 索引验证：有索引 vs 全表扫描 vs 跳过最左列
-- ============================================================

-- Q6-a 走索引：type=range, key=idx_year_cat_score, rows≈104
explain select sum(band_count) from nm_gk_score
where year = 2025 and category = '物理类' and score >= 600;

-- Q6-b 强制全表扫描：type=ALL, key=NULL, rows≈4539
explain select sum(band_count) from nm_gk_score ignore index (idx_year_cat_score)
where year = 2025 and category = '物理类' and score >= 600;

-- Q6-c 跳过最左列 year：type=ALL（验证最左前缀原则）
explain select sum(band_count) from nm_gk_score
where category = '物理类' and score >= 600;
