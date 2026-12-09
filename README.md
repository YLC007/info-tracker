# info-tracker

跟踪上海浦东、虹桥至新加坡的一人往返机票，以及哔哩哔哩、华为的实习职位。采集脚本可以独立运行，也可以交给 XXL-JOB。SQLite 保存每次成功采集的快照和相邻观测之间的变化。

## 五分钟离线练习

在项目根目录使用 macOS 或 Linux 和 Python 3.9+。不需要安装 Python 包。

```sh
python3 -m tracker.cli --config config/demo.json run
python3 -m tracker.cli --config config/demo.json run
python3 -m tracker.cli --config config/demo.json report
```

首次运行会记录两个模拟岗位和一条模拟票价。数据不变时，第二次应显示零变化。把 `examples/flights.json` 中的 1500 改成 1350 再运行，报告会出现一条带前后报价的 `price_changed`。改回示例值即可复原。演示库位于 `data/demo.sqlite3`。

## 使用真实数据

从 [SerpApi](https://serpapi.com/manage-api-key) 获取自己的密钥，并查看账户额度。默认一次 jobs 最多发起两次搜索，一次 flights 发起一次搜索，网络重试或增加页数会增加请求。配置密钥后，运行命令才会开始采集。

```sh
cp -n config/example.json config/local.json
cp -n .env.example .env
# 编辑 .env 填写 SERPAPI_KEY，再将变量导入当前终端
set -a
. ./.env
set +a
python3 -m tracker.cli run --task jobs
```

**机票**　在 `config/local.json` 的 flights 中填写 `departure_date` 和 `return_date`（YYYY-MM-DD），并把 enabled 改为 true。然后执行 `python3 -m tracker.cli run --task flights`。默认比较经济舱、1 名成人、人民币、允许转机的往返搜索结果。脚本取[本次返回报价](https://serpapi.com/google-flights-api)中的最低价。不同次的最低价可能来自不同航班，购买前请核对最终行程、行李和价格。更换日期或筛选条件会开始新的比较。

**招聘**　默认通过 [Google Jobs 索引](https://serpapi.com/google-jobs-api)搜索两家公司，每家读取第一页，按 companies 中的雇主名匹配。可修改 query、公司别名、pages、keywords 和 cities。索引可能漏收或延迟，首次发现也可能是以前发布的岗位。请在[哔哩哔哩招聘](https://jobs.bilibili.com/campus/positions)和[华为实习招聘](https://career.huawei.com/cn/campus-recruitment-job-list?recruitmentType=INTERN)核对在招状态。空结果不会触发下架提醒。接入自行导出的列表时，可将该公司配置改为 `{"name":"huawei","type":"file","path":"data/huawei.json"}`，数据格式见 examples/jobs.json。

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
5. 默认执行器使用 demo。真实模式需要先完成上面的本地配置，在已导出 SERPAPI_KEY 的终端执行 `TRACKER_CONFIG=config/local.json docker compose --env-file xxl/.env -f xxl/compose.yaml up -d executor`。可分别建 jobs 和 flights 两个任务并错开时间。并发采集同一数据库会因文件锁失败，下一次重试可继续。

## 版本控制

提交源码、示例和 CI 工作流。个人日期筛选、密钥、数据库、调度密码与报告均在 .gitignore 中。GitHub Actions 在推送和 PR 时验证 Python 测试并构建 Java 执行器。定时采集由本地 XXL-JOB 负责。
