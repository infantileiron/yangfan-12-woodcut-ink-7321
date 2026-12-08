# 验收记录 · 松螺版房开印准入

本目录测试不依赖 Docker/MySQL：用**文件级 SQLite**（每个会话独立底层连接）替换 MySQL，
用假 Redis 替换队列，在 `backend/` 目录执行：

```sh
python3 -m pytest tests/
```

> 为何不用内存 SQLite + StaticPool：单连接被多线程并发驱动会触发 sqlite3 驱动级错乱
> （事务嵌套、no such table 等）。文件级 SQLite 让每个会话拿到独立连接，才能正确模拟
> 真实数据库的多连接并发与唯一索引兜底。

## 验收点与对应测试

| 业务要求 | 落实方式 | 测试 |
|---|---|---|
| 30 张小基准册、1% 尾部时最低档样片进复测，不误入常规抽检 | 有效单侧尾部阈值抬到 `max(tail, 1/(2N))`，最低并列秩 1/(2N) 必被覆盖 | `test_percentiles.py::test_lowest_reading_enters_recheck_at_one_percent`、`test_algorithm.py::test_small_reference_book_lowest_grade_goes_to_recheck` |
| 复测名单不能铺满整批 | 每批复测上限 = 批内张数 − 1，被截样片回常规抽检并升级整批处置 | `test_algorithm.py::test_recheck_list_never_covers_whole_batch` |
| 6 张挤在同一刻度仍给确定结论 | 同极端度按样本编号稳定截断，结果可复现；批次仍出三态结论 | `test_algorithm.py::test_six_tied_at_same_scale_still_gets_conclusion` |
| 每批给出开印/复测/隔离结论 | 三态：准予开印、复测后开印、批次隔离复测（漂移≥20pp 或铺满风险） | `test_algorithm.py::test_batch_three_state_conclusions` |
| 近 5,000 条整单 ≤ 8 秒，并产出复测清单与批次结论 | 纯标准库 KS 替换 scipy 运行期依赖；5,000 行实测约 0.03 秒 | `test_performance.py::test_analyze_five_thousand_rows_under_eight_seconds` |
| 两名印工提交同一份试印册只留一张准入证 | `(数据版本, 尾部比例)` 的 SHA-256 幂等键 + 数据库唯一索引 | `test_idempotency.py::test_concurrent_submissions_leave_one_permit`、`test_http_workflow.py::test_concurrent_http_submissions_leave_one_run` |
| 重试不新增 | 失败单重置回排队复用原 ID，审计记 `run_retried` | `test_idempotency.py::test_failed_retry_reuses_run_without_new_row` |
| KS 距离口径不变 | 自研实现与 `scipy.stats.ks_2samp` 对拍（环境有 scipy 时） | `test_ks_distance.py::test_ks_matches_scipy_across_cases` |
| 全链路 | 登录→导入→去重提交→worker 执行→漂移清单→签审→交接单 | `test_http_workflow.py::test_full_workflow_and_duplicate_permit` |

## 测试后端与生产的差异

SQLite 不支持行级锁，`SELECT ... FOR UPDATE` 是空操作，并发去重完全依赖唯一索引兜底
（与 MySQL 下唯一索引的最终保证一致）。服务层把 `SQLAlchemyError` 统一转成 409 冲突响应；
生产 MySQL/InnoDB 还有行级锁，让输家在查询阶段即复用同一张准入证，唯一索引是最后一道兜底。

## 结果

`24 passed`，5,000 行整单分析约 0.03 秒（预算 8 秒）。并发用例连续 20 轮无偶发失败。
