# AI Opportunity Radar 演进宪章（CONSTITUTION v1.0）

1. **规格先行（Spec-First）**：一切受管代码（`backend/` 与 `frontend/` 核心代码）的功能新增或业务规则变更，必须先在 `SDD/01-specs/` 中定义明确可测的验收标准（AC）与测试设计，严禁无规格盲写代码。
2. **实证优先于空谈（Empirical Proof Over Speculation）**：任何由大模型或规则分析出的 AI 变现机会，未经沙箱实验探针执行验证（产出真实样稿、跑通单笔经济毛利正收益及技术可行性断言），一律视为「未验证假设（L0/L1）」，严禁直接归入「可实现阶段（L2）」或「高价值投入阶段（L3）」。
3. **证伪反哺闭环（Falsification Memory）**：沙箱实验中证实不可行（如成本倒挂、接口封锁、缺乏客观验收条件）的机会，必须归入「证伪淘汰库（FALSIFIED）」并记录根因，自动作为负向约束反哺上游变现研究 Agent，避免重复推荐伪机会。
4. **双模一致性（Dual-Mode Parity）**：所有新增看板特性必须同时兼容 **FastAPI 常驻服务模式** 与 **GitHub Actions + GitHub Pages 零成本静态托管模式**。
5. **高价值机会工程化衔接（Opportunity-to-SDD Bridge）**：晋升至「L3 高价值重点投入」的变现机会，系统应自动产出符合 `openSDD` 标准格式的 `L1-FEATURE_SPEC.md` 规格书草案，驱动该变现管线的持续工程化迭代。
