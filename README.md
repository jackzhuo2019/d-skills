# d-skills

AI Agent 技能集合，用于扩展 Agent 的能力。

## 目录结构

```
d-skills/
├── skills/
│   └── wechat-publish/    # 微信公众号草稿自动发布
└── README.md
```

## 已收录技能

| 技能 | 说明 | 触发词 |
|------|------|--------|
| [wechat-publish](skills/wechat-publish/) | 微信公众号草稿自动发布 | "发公众号"、"发布到公众号" |

## 使用方式

将 `d-skills` 目录添加到 Agent 的技能路径中，Agent 会自动发现 `skills/*/SKILL.md` 并注册对应的技能。

## 添加新技能

1. 在 `skills/` 下创建新目录，目录名即为技能名（kebab-case）
2. 添加 `SKILL.md`，包含 frontmatter（`name`, `description`）和执行流程说明
3. 若有辅助脚本，放在 `scripts/` 子目录下

```
skills/
└── my-skill/
    ├── SKILL.md
    └── scripts/
        └── helper.py
```

## SKILL.md 格式

```yaml
---
name: my-skill
description: "技能描述，用于 Agent 自动匹配用户意图"
agent_created: true  # 可选，标识是否由 Agent 自动生成
---

# 技能标题

## 概述
...

## 触发词
...

## 执行流程
...
```