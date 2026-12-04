# sme-contract-redline-auditor (v1.0.0)

中小企业高频商业合同（采购/外包/代理/租赁）「霸王条款 + 人民币大小写金额一致性」签前排雷 Agent Skill（零第三方依赖，支持原生 `.docx`）。

## 核心排雷能力
- **人民币大小写精确比对**：0 容差拦截中文大写与阿拉伯小写金额差额。
- **法定红线硬核验**：《民法典》第 586 条 20% 定金上限 + 最高法《法释〔2024〕11号》「背靠背」无效付款条款预警。
- **霸王条款与 Word 交付排雷**：拦截单方变更权、无限赔偿、背景 IP 侵占、>30% 违约金、未清除修订记录与内部批注。

## 快速开始
```bash
python3 audit_contract.py --file outsourcing_agreement.docx --type outsourcing
```

## 开源协议
MIT License
