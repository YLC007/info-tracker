# info-tracker

跟踪上海浦东、虹桥至新加坡的一人往返机票，以及哔哩哔哩、华为的实习职位。采集脚本可以独立运行，也可以交给 XXL-JOB。SQLite 保存每次成功采集的快照和相邻观测之间的变化。

每次执行 `run`（含 jobs、flights、all）都会在项目的 `reports/` 下保存一份独立 Word 报告。报告包含本次全部匹配结果、变化、来源链接和失败情况，北京时间写入文件名。零变化也会保存，历史报告不会被覆盖。终端最后一行给出文件路径，`report` 命令仍只读取历史记录。XXL-JOB 容器生成的报告也会保存到宿主机同一目录。报告不上传 GitHub。

## 五分钟离线练习

在项目根目录使用 macOS 或 Linux 和 Python 3.9+。先在项目虚拟环境安装基础依赖。

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install .
python3 -m tracker.cli --config config/demo.json run
python3 -m tracker.cli --config config/demo.json run
python3 -m tracker.cli --config config/demo.json report
```

首次运行会记录两个模拟岗位和一条模拟票价。数据不变时，第二次应显示零变化。把 `examples/flights.json` 中的 1500 改成 1350 再运行，报告会出现一条带前后报价的 `price_changed`。改回示例值即可复原。演示库位于 `data/demo.sqlite3`。

## 使用真实数据

在项目根目录运行下面的命令即可联网采集招聘信息。个人配置和历史数据只保存在本机。

```sh
cp -n config/example.json config/local.json
python3 -m tracker.cli run --task jobs
python3 -m tracker.cli report
```

**招聘**　默认下载 [job_radar 每日发布的岗位快照](https://github.com/lijiaqi-AI-Product-Manager/job_radar/releases/tag/data-latest)，不需要账号或密钥。首次下载约 90 MB，解压需要更多磁盘空间。每次运行会检查上游 SHA-256，未更新时复用本地副本。全量快照暂存在 data/radar，写入跟踪库时只选匹配公司别名、类型为实习、上游未标记关闭且未超过已知截止日的条目。快照可能漏收或滞后，请点击岗位链接核实。首次发现是本机收录时间。岗位关键词和城市可在 jobs 中设置。若使用旧配置，可先用 `--config config/example.json` 体验新版；旧版 `job_search` 适配器仍可使用 SerpApi。

**机票**　默认使用 Google Flights 公开搜索页，不需要 API 密钥。每次按上海时间查询明天、后天和大后天出发的三组日期，各停留三晚后返回。每组分别查询浦东和虹桥，共 6 次搜索。脚本核对往返日期、起降机场和结果卡片的人民币往返总价，只保存页面实际显示的最低报价与链接。网页改版、未显示报价或线路校验失败时，该组报错，不更新基线。该价格是去程选择页显示的往返起价，最终返程组合、行李和下单价格需另行确认。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-flights.txt
.venv/bin/python -m tracker.cli run --task flights
# 同时执行机票与招聘任务
.venv/bin/python -m tracker.cli run --task all
```

默认一人经济舱，允许转机。比较历史时只对照同一机场、同一往返日期和条件。固定出行日期可用 flights.date_mode 设为 fixed 并填 departure_date、return_date。另支持将 flights.provider 设为 serpapi 切换到 [Google Flights API 服务](https://serpapi.com/google-flights-api)，该模式需要在本地 .env 配置 SERPAPI_KEY，每次三组日期通常消耗 3 次搜索。两种来源分别记录历史。

**查看历史**　运行 `python3 -m tracker.cli report` 查看最近 100 条事件。完整采集历史位于 data/live.sqlite3 的 snapshots 表，runs 表记录每个来源的成功或失败。某个来源失败不会覆盖该来源的基线，也不会阻止其他来源。进程返回非零退出码，便于调度器重试。测试命令为 `python3 -m unittest discover -s tests -v`。

## 用 XXL-JOB 练习定时采集

需要 Docker 和 Compose v2。采用 [XXL-JOB 3.4.1](https://github.com/xuxueli/xxl-job/tree/3.4.1)。MySQL 保存调度配置，Admin 计算触发时间，Java 执行器收到任务后启动 Python 并回传日志和退出状态。业务快照保存在宿主机 data 目录。

1. 在项目根目录运行下面的命令。setup 从固定版本下载并校验建表脚本，生成本地随机数据库密码和通信令牌。首次构建需联网。
   ```sh
   python3 xxl/setup.py
   docker compose --env-file xxl/.env -f xxl/compose.yaml up -d --build
   ```
2. 打开 [本机调度中心](http://127.0.0.1:8080/)。初始账号 admin，密码 123456，首次登录后修改。执行器管理中新建 AppName 为 `info-tracker` 的执行器，选择自动注册。等待列表出现 `http://executor:9999/`。如果没有出现，检查 compose logs 中 admin 和 executor 的启动日志及 token。
3. 在任务管理中新建任务，选择这个执行器，运行模式 BEAN，JobHandler 填 `collect`，任务参数填 `all`（也可用 `jobs` 或 `flights`）。选择单机串行、失败重试 1 次。先点“执行一次”，打开调度日志查看处理结果，首次看到基线，第二次看到零变化。使用错误参数可以练习查看失败原因和重试日志。
4. 练习定时触发时可设置 CRON `0 0 9 * * ?`（每天上海时间 09:00），保存后点启动。任务仅在 Docker 和本机运行时触发。练习结束可停止任务或执行 `docker compose --env-file xxl/.env -f xxl/compose.yaml down`。数据卷会保留。
5. 默认执行器使用 demo。真实模式需要先完成上面的本地配置，在终端执行 `TRACKER_CONFIG=config/local.json docker compose --env-file xxl/.env -f xxl/compose.yaml up -d executor`。可分别建 jobs 和 flights 两个任务并错开时间。并发采集同一数据库会因文件锁失败，下一次重试可继续。

## 版本控制

提交源码、示例和 CI 工作流。个人日期筛选、密钥、数据库、调度密码与报告均在 .gitignore 中。GitHub Actions 在推送和 PR 时验证 Python 测试并构建 Java 执行器。定时采集由本地 XXL-JOB 负责。
