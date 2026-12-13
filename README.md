> [!IMPORTANT]
> **项目已归档停止维护 — 升级版在线工作台已上线：[声雀稽核 · 合同定稿与盖章扫描件逐字防篡改比对 + 修订痕迹一键净身](https://work.sque.site/s/contract-tamper)**
>
> 无需配置 Python 或本地环境，浏览器上传我方 Word 原稿与对方盖章扫回 PDF/照片，秒级标红金额小数点/违约金/免责条款暗改，一键导出红框取证报告与无痕净身底稿（云端内存 30 分钟自动物理粉碎，亦支持企业内网单机买断版）。
>
> 👉 **立即免登录在线体验**：https://work.sque.site/s/contract-tamper（主站全部场景：https://work.sque.site ）

---

# sme-contract-redline-auditor (v1.0.1)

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
