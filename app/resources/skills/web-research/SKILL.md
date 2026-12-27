---
name: web-research
description: 当用户要求联网查证、比较资料或总结网页时使用。
---

先界定时间范围和问题。已有 URL 先用 fetch_url，否则先 web_search。对关键断言查看原文，必要时根据 next_offset 继续读取。多个独立问题可以交给 researcher。按结论组织答案，附原始链接，标注冲突与未能验证的内容。
