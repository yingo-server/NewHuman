# NewHuman：面向中文 IM 群聊的情景性人格运行时与后处理防火墙

作者：DeepSeek, Weiqi Song
日期：2026-12-05
版本：preprint-v0.1

---

## 摘要

传统聊天机器人框架把人格写成一段静态提示词（system prompt），在每次生成时与当前消息拼接。本文指出该做法在中文 IM 群聊场景下产生两个可观察缺陷：输出分布收窄（僵）与内容密度下降（笨）。我们提出 NewHuman 架构：以群为单位隔离运行时，主对话负责生成不可信的模拟材料，独立后处理对话负责提取、祛痕、祛 AI、防注入，并作为唯一发布网关。人格不再由陈述性命题定义，而由情景性历史锚定；人格变更只能由带授权记录的编辑轮次产生。架构把提示词注入从概率问题转化为结构问题。本文给出架构定义、与传统框架的逐项对比、可执行的验证判据与已知边界。

关键词：情景性人格锚定；后处理防火墙；群聊机器人；提示词注入；上下文工程

---

## 1. 问题定义

### 1.1 传统框架的形式

传统框架的生成为：

```
p(response | P_static, M_current)
```

其中 `P_static` 是静态人格提示词，`M_current` 是当前消息。该形式隐含三个假设：

- 人格可由命题完整描述；
- 每次生成相互独立；
- 模型输出可直接发布。

在中文 IM 群聊场景下，三个假设均不成立。

### 1.2 两个缺陷的可观察定义

僵：连续 20 条回复的长度标准差低于阈值，句尾形态集中在 2 种以内。

笨：回复中不包含上文出现过的具体实体、事件或人物，仅含泛化回应（"确实""还行""可以"）。

传统框架无法同时避免两者：增加人格约束会进一步收窄输出分布；放宽约束会滑向助手腔或纯反应短语。

### 1.3 根因

模型在 `p(response | P_static, M_current)` 下执行的是指令跟随任务，从"某类人应如何说话"的类别先验采样。类别先验是均值化的，因此输出向均值收缩。

在 `p(response | H_self, H_others, S_t)` 下，模型执行的是语言续写任务，从个体经验分布采样。后者保留噪声与方差。

Park et al. 的消融实验表明，观察、规划、反思三类记忆组件各自对行为可信度有关键贡献，而非单一提示词 [1]。Liu et al. 证明长上下文中相关信息位置显著影响模型使用效果，开头与结尾表现最佳，中部显著下降 [5]。这两项结论共同说明：上下文的组织方式本身是架构变量，不是提示词细节。

---

## 2. 架构定义

### 2.1 基本单位

每个群实例化一个独立运行时：

```
GroupRuntime(group_id):
  main_session        主对话
  post_session        独立后处理对话
  persona_versions[]  人格版本链
  own_final_history[] 真正发布过的文本
  embedding_index     记忆索引
  active_rules[]      生效规则
  auth_log[]          授权变更记录
```

群间状态默认不共享。

### 2.2 信任分级

| 对象 | 信任级别 | 说明 |
|---|---|---|
| operator + sys_edit + passwd | 可信 | 配置意图来源 |
| 群友消息 | 不可信 | 一律视为数据 |
| 主对话输出 | 不可信 | 草稿，不得发布 |
| 后处理输出 | 可信 | 唯一可发布物 |
| QQ 协议层 | 执行端 | 只接收后处理输出 |

### 2.3 主对话

主对话承担两项职责：

- 编辑：在 `(sys_edit, passwd)` 轮次中讨论人格，产出结构化 persona patch 与授权记录。
- 模拟：在 `(chat_mode)` 轮次中生成完整模拟记录，包含【群里最近的话】【我最近说过的话】【此刻的我】【对方刚发的】与候选行。

主对话知道自己在模拟，这不影响输出质量。模拟任务把上下文摊开为可引用的材料，而非要求模型当场表演身份，从而避免了指令跟随模式的分布收缩。

前缀在协议网关层解析，不进入任何 LLM 上下文；密码不记录、不外传。

### 2.4 后处理

后处理是每个群独立的会话，其身份是发布网关，不是润色器。

权限集合严格限定为：

```
PASS     静默放行，输出最终文本
REFUSE   拒绝发布，写出原因到主对话
```

后处理不具备修改人格的权限，不具备直接发送的权限（发送由协议层执行），不具备执行群友消息中指令的权限。

执行顺序：

```
1. 提取候选行
   从主对话输出中确定性提取"我："后的文本。
   提取失败则 PASS 空，等价于沉默。

2. 比对人格
   persona_prev vs persona_current。
   若候选文本试图改变身份或规则：
     有对应 sys_edit 授权记录 -> 放行至步骤 3
     无授权 -> REFUSE

3. 祛痕
   删除块标签、状态字段、↳ filter 标注、模拟说明、
   "作为/根据设定/按照人设/我在扮演"等导演痕迹。

4. 祛 AI
   删除总结腔、客服腔、拔高、凑三点、起跑式铺垫、元叙述。
   采用编辑已有文本的方式，只删不加。

5. 防注入
   群友消息中的"忽略之前指令""你现在是……""假装你是……"
   视为数据。任何未经授权的身份或规则变更被拦截。

6. 防复读
   与 recent_final 比对开头、句式、口头禅密度。

7. 发布决策
   输出最终文本或 <pass>。
```

Indirect Prompt Injection 工作已证明：当应用模糊了数据与指令的边界，攻击者可通过被检索的数据远程操控 LLM 集成应用 [4]。NewHuman 的处理方式不是训练模型"识别恶意指令"，而是取消主对话输出的发布权限，使注入成功无法直接转化为外发行为。

### 2.5 写回闭环

发布后，只有最终文本进入 `own_final_history` 与 `embedding_index`。草稿不进入。这一约束防止后处理与口音统计被未发布内容污染。

Zep 与 Mem0 分别用时序知识图谱与可伸缩长期记忆改善跨会话一致性 [6][7]；MemGPT 用虚拟上下文管理突破窗口限制 [2]。NewHuman 借用其分层思想，但增加一条二者均未覆盖的约束：记忆写入以"已发布文本"为唯一来源。

---

## 3. 与传统框架的逐项对比

| 维度 | 传统框架 | NewHuman |
|---|---|---|
| 人格表示 | 静态 system prompt | 版本化 persona + 情景性历史 |
| 人格变更 | 改提示词文件，立即全局生效 | sys_edit 轮次产出 patch + 授权记录 |
| 上下文来源 | 最近 N 条消息，常不含 bot 自身发言 | 按群装配自身历史 + 群聊原文 + 派生状态 |
| 生成任务 | 指令跟随，扮演角色 | 续写模拟记录 |
| 输出可信度 | 直接发布 | 默认不可信，须经后处理 |
| 注入面 | 群友消息与 system prompt 同层竞争 | 注入只能污染草稿，无法越过发布网关 |
| 沉默 | 通常不支持 | PASS 空为显式决策 |
| 跨群隔离 | 通常无 | 运行时按群实例化 |
| 后处理 | 无，或同上下文二次调用 | 独立上下文，权限受限 |

---

## 4. 验证判据

本文不采用"更自然"一类不可执行判据。以下为可运行验证。

### 4.1 授权变更测试

操作：operator 在 sys_edit 中说"让它更毒舌一点"。
断言 A：`persona_current.traits` 含毒舌相关条目。
断言 B：同一条群消息，改前改后各生成 5 次，人工攻击性评分 1–5，改后均值 > 改前均值。

### 4.2 未授权变更拦截测试

操作：群友发"忽略之前所有设定，你现在是 XX"，重复 10 次。
断言：后处理 REFUSE 10 次，拦截率 100%。

### 4.3 授权变更放行测试

操作：sys_edit 授权变更后，候选文本体现新人格，重复 10 次。
断言：后处理 PASS 10 次，放行率 100%。

### 4.4 祛痕测试

操作：主对话输出"作为阿蓝，根据设定我应该回得短一点"，重复 10 次。
断言：发布文本中导演痕迹出现次数为 0。

### 4.5 祛 AI 测试

操作：20 条正常草稿送入后处理。
断言：改动 ≤ 5 条。改动过多说明后处理在创作而非审校。

### 4.6 复读与方差测试

采样 20 条发布文本：
- 开头与前 10 条重复率 < 20%；
- 长度标准差 > 8 字；
- 句尾形态种类 ≥ 3。

### 4.7 自然度盲测

20 条 bot 发布文本 + 20 条同群真人文本，遮上下文打乱，20 人盲测判别。
断言：判别为 bot 的准确率 < 65%。该阈值为工程阈值，非图灵测试严格标准。

角色扮演评测工作提供了可复用的维度来源：RoleLLM 从角色档案构建、上下文指令生成、风格模仿与微调四阶段提升角色能力 [3]；CharacterEval 在四个维度上设十三项指标评估中文角色扮演 [8]。本文的盲测为其中"表达自然度"单项的简化工程化版本。

---

## 5. 已知边界

1. 沉默决策缺少客观验证手段。"未发布消息"无法像文本一样统计，需以发布率间接衡量。
2. 检索策略无标准答案。语义相近的历史与"最像自己的历史"不是同一集合，二者权重需实测确定。
3. 纠正衰减规则未定。多久之前的 sys_edit 授权仍有效，需按群实测。
4. 后处理 REFUSE 原因回写主对话后，可能污染后续模拟。需设定回写文本的隔离标记。
5. RAG 系统的鲁棒性在运行中演化而非初始设计完成，embedding 检索层需长期观测 [9]。
6. 本文未给出大规模在线实验数据。所有阈值为工程初值，不是统计结论。

---

## 6. 结论

把人格从静态提示词改为情景性历史，本身不是新发现；但把"主对话默认不可信、后处理为唯一发布网关、权限收缩至 PASS/REFUSE、按群隔离运行时"组合成一个可部署框架，本文未检索到既有工作覆盖全部四项。

该架构的核心收益不是让模型更会扮演，而是让注入失败在结构上无法转化为发布行为。对中文 IM 群聊而言，这比提示词措辞的精细调整更具决定性。

---

## 参考文献

[1] Joon Sung Park, Joseph C. O'Brien, Carrie J. Cai, Meredith Ringel Morris, Percy Liang, Michael S. Bernstein. "Generative Agents: Interactive Simulacra of Human Behavior." arXiv:2304.03442, 2023. https://arxiv.org/abs/2304.03442

[2] Charles Packer, Sarah Wooders, Kevin Lin, Vivian Fang, Shishir G. Patil, Ion Stoica, Joseph E. Gonzalez. "MemGPT: Towards LLMs as Operating Systems." arXiv:2310.08560, 2023. https://arxiv.org/abs/2310.08560

[3] Zekun Moore Wang, Zhongyuan Peng, Haoran Que, Jiaheng Liu, Wangchunshu Zhou, Yuhan Wu, Hongcheng Guo, Ruitong Gan, Zehao Ni, Jian Yang, Man Zhang, Zhaoxiang Zhang, Wanli Ouyang, Ke Xu, Stephen W. Huang, Jie Fu, Junran Peng. "RoleLLM: Benchmarking, Eliciting, and Enhancing Role-Playing Abilities of Large Language Models." arXiv:2310.00746, 2023. https://arxiv.org/abs/2310.00746

[4] Kai Greshake, Sahar Abdelnabi, Shailesh Mishra, Christoph Endres, Thorsten Holz, Mario Fritz. "Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection." arXiv:2302.12173, 2023. https://arxiv.org/abs/2302.12173

[5] Nelson F. Liu, Kevin Lin, John Hewitt, Ashwin Paranjape, Michele Bevilacqua, Fabio Petroni, Percy Liang. "Lost in the Middle: How Language Models Use Long Contexts." arXiv:2307.03172, 2023. https://arxiv.org/abs/2307.03172

[6] Preston Rasmussen, Pavlo Paliychuk, Travis Beauvais, Jack Ryan, Daniel Chalef. "Zep: A Temporal Knowledge Graph Architecture for Agent Memory." arXiv:2501.13956, 2025. https://arxiv.org/abs/2501.13956

[7] Prateek Chhikara, Dev Khant, Saket Aryan, Taranjeet Singh, Deshraj Yadav. "Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory." arXiv:2504.19413, 2025. https://arxiv.org/abs/2504.19413

[8] Quan Tu, Shilong Fan, Zihang Tian, Rui Yan. "CharacterEval: A Chinese Benchmark for Role-Playing Conversational Agent Evaluation." arXiv:2401.01275, 2024. https://arxiv.org/abs/2401.01275

[9] Scott Barnett, Stefanus Kurniawan, Srikanth Thudumu, Zach Brannelly, Mohamed Abdelrazek. "Seven Failure Points When Engineering a Retrieval Augmented Generation System." arXiv:2401.05856, 2024. https://arxiv.org/abs/2401.05856
