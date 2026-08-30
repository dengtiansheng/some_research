# 行动教练：佳明与 iPhone 日历接入

首版只接入两类最小事实：昨夜睡眠/当天运动摘要，以及用户选定日历的事件。不会采集连续定位、录音、屏幕内容或完整健康档案。

## 1. 配置 Garmin 行动上下文

在 `garmin_watch` 部署健康 API 时，设置一个随机的 `LIFE_COACH_API_KEY`（至少 32 位）。它只用于 `?view=life-context`，该接口仅输出：睡眠开始/结束/时长/评分、当天运动次数和分钟数。

若使用仓库里的 `tools/deploy_wolo_update.py`，先在部署终端设置同名环境变量；该脚本会拒绝在没有这个值的情况下发布，避免意外把受限接口部署成无密钥状态。

部署时把同一个值配置到 `some_research`：

```dotenv
GARMIN_LIFE_CONTEXT_URL=https://你的-health-api/health?view=life-context
GARMIN_LIFE_CONTEXT_API_KEY=与健康平台相同的随机密钥
```

行动教练服务端会把上游结果缓存 5 分钟；读取失败时页面只显示“佳明数据暂不可用”，不会猜测睡眠或运动。

## 2. 配置 iPhone 快捷指令日历同步

在 `some_research` 配置：

```dotenv
LIFE_SHORTCUT_TOKEN=至少32位随机密钥
```

在 iPhone 的“快捷指令”里创建一个个人快捷指令：

1. 使用“查找日历事件”，范围设为今天到未来 7 天，并只选择你允许同步的日历。
2. 对每个事件建立字典：`id`、`date`、`start`、`end`、`title`、`category`。`id` 可用“日历名 + 开始时间 + 结束时间 + 标题”的拼接值；不愿同步标题时可留空，但应仍用标题参与 `id`，避免同一时段事件冲突。
3. 将这些字典放进 `events` 列表。
4. 使用“获取 URL 内容”：

```text
方法：POST
URL：https://你的 some_research 域名/api/life/calendar-events
请求头：Authorization: Bearer <LIFE_SHORTCUT_TOKEN>
请求体：JSON
{
  "events": [ ... ]
}
```

建议每天早晨通过个人自动化运行一次，也可以在日历大幅调整后手动运行。接口最多接收 50 个事件，只接受这个令牌写入；网页端不会保存日历备注、参与者或原始日历权限。

## 3. 验证

打开“今天”页后应看到：佳明睡眠/运动摘要（如果已配置）和“日历已同步 N 个今日事件”。这些都是候选事实，晚间确认仍然是当天是否完成的唯一依据.
