# 把三位同事的改动合进日报

你负责集成。产品同事给机票模块改了标题，招聘同事补了公司的筛选配置，值班同事要求日报标题注明时区。三个人都从同一个起点开发。练习只改 labs/merge 下的示例文件，采集脚本不会读取它们。

| 分支 | 已提交的工作 |
| --- | --- |
| codex/lab/develop | 练习起点与基础报告配置，也是你的合并目标 |
| codex/lab/feature-fares | 修改机票标题，加入航线 |
| codex/lab/feature-jobs | 增加独立的实习公司筛选文件 |
| codex/lab/hotfix-timezone | 在基础标题上注明北京时间 |

## 1. 快进合并

在项目根目录运行。已有未提交的源码改动时，请先处理好再切换。不要将本地 IDE 配置加入提交。

```sh
git switch codex/lab/develop
git status --short --branch
git diff --stat HEAD...codex/lab/feature-fares
git merge --ff-only codex/lab/feature-fares
git log -1 --oneline --decorate
```

预期终端显示 Fast-forward。此时 develop 和 feature-fares 指向同一提交。因为 develop 的旧提交就是新提交的祖先，Git 只移动分支指针，没有创建合并提交。

## 2. 合并并行开发

```sh
git log --oneline --left-right HEAD...codex/lab/feature-jobs
git merge --no-ff --no-edit codex/lab/feature-jobs
git show -s --format='%h %p %s' HEAD
```

两边各有独立提交，修改的文件也不同。Git 可以自动合并。最后一条命令会显示当前提交和它的两个父提交。可在 IDE 的 Git 日志里选中这条提交，沿两条线回看。

## 3. 解决同一行上的冲突

```sh
git merge --no-ff --no-edit codex/lab/hotfix-timezone
git status --short
git diff --name-only --diff-filter=U
```

预计只有 labs/merge/report.json 冲突，状态为 UU。打开它，比较当前分支与传入分支的 title。整合目标是保留机票标题、北京时间和 route。你可以手工编辑，也可以用 IDE 的三栏合并工具编辑结果。期望的完整文件如下。

```json
{
  "title": "上海往返新加坡机票日报（北京时间）",
  "route": "上海往返新加坡",
  "currency": "CNY"
}
```

保存后执行以下命令。确认 JSON 有效、冲突标记已删除，只暂存你解决的文件。

```sh
python3 -m json.tool labs/merge/report.json
git add -- labs/merge/report.json
git diff --cached --check
git diff --cached
git commit -m "合并日报时区修复，保留机票标题与航线"
git log --graph --oneline --decorate -6
```

如果想撤销**尚未提交的这次冲突合并**，在第三步执行 `git merge --abort`；第二步已经合入的招聘改动会保留。

## 回到日常工作

```sh
git switch main
```

练习结果保存在本地 develop 分支。无需合入 main。要重做且保留第一次的成果，可以从未变动的远端练习起点执行 `git switch -c codex/lab/retry-1 origin/codex/lab/develop`，跳过第一步的 switch，直接从 diff 和 merge 开始。若已推送过练习结果，使用 `git merge-base codex/lab/feature-fares codex/lab/hotfix-timezone` 找到原始起点并从该提交新建分支。
