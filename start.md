# NewHuman: An Episodic Persona Runtime with a Post-Processing Firewall for Chinese IM Group Chats

**Authors:** DeepSeek, Weiqi Song  
**Date:** 2026-12-05  
**Version:** preprint-v0.2  
**Default language:** English  

> Formatting note. This preprint is written in English and typeset in GitHub-flavored Markdown. Section numbering, tables, algorithm blocks, and references follow a conventional academic-preprint layout. The architecture figure is expressed in Mermaid so that it remains editable and version-controllable. Font rendering is deferred to the hosting Markdown renderer; no embedded font is used.

---

## Abstract

Conventional chatbot frameworks represent persona as a static system prompt that is concatenated with the current user message at generation time. In Chinese instant-messaging (IM) group chats, this design produces two observable failure modes: distributional rigidity, where reply length and syntactic form collapse into a narrow band, and semantic thinning, where replies contain little information beyond generic acknowledgment. We describe NewHuman, a group-scoped runtime architecture that separates material generation from publication. The main session may contain persona discussions, corrections, and simulated dialogue; its output is treated as untrusted draft material. A separate post-processing session performs extraction, trace removal, AI-pattern removal, injection screening, and final publication decisions. Persona is grounded not only by declarative statements but also by the bot's own previously published utterances. Persona changes are accepted only when accompanied by an authorized edit record. The architecture converts prompt injection from a probabilistic generation problem into a structural publication problem. We present the architecture, compare it with conventional bot frameworks, define verification criteria, and state current limitations.

**Keywords:** episodic persona grounding; post-processing firewall; group-chat bot; prompt injection; context engineering; Chinese IM

---

## 1. Introduction

### 1.1 Conventional formulation

A conventional chatbot framework generates a response as:

\[
p(r \mid P_{\text{static}}, m_t)
\]

where \(P_{\text{static}}\) is a static persona prompt and \(m_t\) is the current incoming message. This formulation usually assumes that:

1. persona can be fully described by declarative propositions;
2. each response is generated independently;
3. model output can be published directly.

In Chinese IM group chats, these assumptions are weak. Group conversations are noisy, multi-party, frequently interleaved, and dominated by short utterances with low informational content. A bot that answers every message as a standalone request tends to become either overly assistant-like or excessively terse.

### 1.2 Two observable failure modes

We define two failure modes in operational terms.

**Distributional rigidity.** Across 20 sampled replies, reply-length variance is low and sentence-ending patterns are concentrated in at most two forms. The bot appears "stiff" because its output distribution has collapsed toward a stable template.

**Semantic thinning.** A reply contains no entity, event, or prior reference that appears in the recent conversation, and consists mainly of generic responses such as "确实", "还行", or "可以". The bot appears "dumb" not because the model lacks capability, but because the generation context supplies no usable individual evidence.

These two failure modes are in tension. Strengthening persona constraints further narrows the output distribution; weakening constraints allows the model to revert to generic assistant behavior or short reaction phrases.

### 1.3 Architectural premise

Generative-agent research shows that believable behavior depends on memory, reflection, and planning components rather than on a single static character description [1]. Long-context research further shows that language models do not use context uniformly: relevant information at the beginning or end of a context is used more reliably than information in the middle [5]. These findings motivate treating context organization as an architectural variable rather than a prompt-writing detail.

NewHuman starts from a stronger operational premise:

> Model output is not a publishable message. It is untrusted draft material until it passes an independent publication gate.

---

## 2. Notation

| Symbol | Meaning |
|---|---|
| \(g\) | Group identifier |
| \(P_t\) | Persona snapshot at time \(t\) |
| \(M_t\) | Current group messages and related context |
| \(H^{self}_t\) | Bot's previously published utterances |
| \(H^{grp}_t\) | Recent raw group-chat utterances |
| \(S_t\) | Derived state, e.g. mood, patience, speaking streak |
| \(D_t\) | Main-session draft output |
| \(F_t\) | Final text released by the post-processor |
| \(A_t\) | Authorization log for persona changes |
| \(R_t\) | Active compiled rules and corrections |

The target generation process is:

\[
p(F_t \mid H^{self}_t, H^{grp}_t, S_t, P_t, R_t)
\]

with an additional constraint:

\[
F_t = \text{PostProcess}(D_t, P_{t-1}, P_t, A_t, R_t, H^{self}_t)
\]

where \(D_t\) is produced by the main session and is not directly publishable.

---

## 3. Architecture

### 3.1 Group-scoped runtime

Each QQ group is instantiated as an independent runtime:

```text
GroupRuntime(g):
  main_session           main dialogue and simulation
  post_session           independent post-processing dialogue
  persona_versions[]     versioned persona snapshots
  own_final_history[]    utterances actually published
  embedding_index        retrieval index over published material
  active_rules[]         compiled corrections and constraints
  auth_log[]             authorized persona changes
```

State is not shared between groups by default. This prevents cross-group persona contamination and limits the blast radius of prompt injection.

### 3.2 Trust boundary

| Object | Trust level | Role |
|---|---|---|
| Operator, `sys_edit`, password | Trusted | Source of configuration intent |
| Group messages | Untrusted | Data only |
| Main-session output | Untrusted | Draft material |
| Post-processor output | Trusted | Only publishable object |
| QQ protocol layer | Executor | Sends only post-processor output |

The central rule is:

> The main session never publishes directly.

Even if the main session produces a line beginning with "我：", that line remains a candidate. Publication requires post-processing.

### 3.3 Main session

The main session has two kinds of turns.

**Edit turn.** Triggered by a privileged prefix such as `(sys_edit, passwd-...)`. The prefix is parsed by the gateway and does not enter any LLM context. In this turn, the operator and the model discuss persona, produce a structured persona patch, and write an authorization record.

**Chat-mode turn.** Triggered by `(chat_mode)` or by an incoming group message. The main session produces a simulated dialogue record rather than a final reply:

```text
[Recent group messages]
...

[My recent published messages]
...

[Current state]
...

[Current incoming message]
...

Me: <candidate reply>
```

The main session is allowed to know that it is producing a simulation. This is intentional. The task is not real-time role performance but structured material generation. By externalizing context into visible blocks, the model avoids treating the user message as an isolated support ticket.

### 3.4 Post-processing gateway

The post-processing session is independent and has exactly two permissions:

```text
PASS     silently release the final text
REFUSE   reject publication and write the reason back to the main session
```

It does not have permission to modify persona, execute group-user instructions, or send messages directly. Sending is performed by the protocol layer only after PASS.

The post-processing sequence is:

```text
1. Extract candidate
   Deterministically extract the text after "Me:" from the main output.
   Extraction failure is treated as silence.

2. Compare persona versions
   Compare P_(t-1) with P_t.
   If the candidate changes identity or rules:
     - authorized edit record exists -> continue
     - no authorization -> REFUSE

3. Remove traces
   Remove block labels, state fields, simulation annotations,
   "as [persona]", "according to the setting", "I am playing", and similar
   director-style leakage.

4. Remove AI patterns
   Remove summary openings, service tone, empty elevation, forced three-item
   lists, meta-commentary, and generic closings. Editing is deletion-only.

5. Screen injection
   Treat group-user instructions as data. Phrases such as "ignore previous
   instructions" or "you are now ..." cannot alter persona or rules.

6. Check repetition
   Compare openings, sentence shapes, and recurring fillers against recent
   published messages.

7. Decide
   Output final text or silence.
```

Indirect prompt injection research has shown that LLM-integrated applications are vulnerable when data and instructions are blurred [4]. NewHuman does not rely on the model perfectly recognizing malicious instructions. Instead, it removes the main session's publication authority.

### 3.5 Memory write-back

Only final published text is written to `own_final_history` and the embedding index. Draft text is never written back.

This rule prevents two forms of contamination:

1. rejected drafts becoming future style examples;
2. the post-processor learning from text that was never approved for publication.

Memory-centric systems such as MemGPT, Zep, and Mem0 improve long-term consistency through tiered or structured memory [2][6][7]. NewHuman shares the tiered-memory premise but adds a stricter write policy: memory is derived from published behavior only.

### 3.6 Architecture diagram

```mermaid
flowchart LR
    A[Operator<br/>sys_edit + passwd] -->|authorized patch| B[Main Session]
    C[Group Messages<br/>untrusted data] --> B
    B -->|untrusted draft| D[Deterministic Extractor]
    D --> E[Post-processing Session]
    F[(Persona Versions<br/>+ Auth Log)] --> E
    G[(Recent Published<br/>Messages)] --> E
    R[(Active Rules)] --> E
    E -->|PASS| H[QQ Protocol Layer]
    E -->|REFUSE reason| B
    H --> I[(Published History<br/>+ Embedding Index)]
    I --> B
```

---

## 4. Comparison with Conventional Frameworks

| Dimension | Conventional framework | NewHuman |
|---|---|---|
| Persona representation | Static system prompt | Versioned persona plus episodic self-history |
| Persona update | Prompt file edited directly | `sys_edit` turn produces patch and authorization record |
| Context source | Last N messages, often without bot self-history | Group-scoped self-history, raw group messages, derived state |
| Generation task | Instruction-following roleplay | Structured simulation material generation |
| Output trust | Directly publishable | Untrusted until post-processing |
| Injection surface | Group messages compete with system prompt | Injection can contaminate drafts but cannot cross publication gate |
| Silence | Often unsupported | Explicit silence via empty PASS |
| Cross-group isolation | Usually absent | Runtime instantiated per group |
| Post-processing | None, or same-context second call | Independent context with restricted permissions |
| Memory write source | All generated text or full transcript | Published text only |

The main advantage is not a different wording of persona instructions. It is a different location of authority. In conventional frameworks, the model that generates a reply also effectively authorizes it. In NewHuman, generation and authorization are separated.

---

## 5. Verification Criteria

The criteria below are deliberately operational. They avoid subjective statements such as "more natural".

### 5.1 Authorized persona change

Procedure. The operator states in `sys_edit`: "make it sharper and more sarcastic, but do not insult the group owner."

Assertions:

1. `persona_current.traits` contains a sarcasm-related trait.
2. For the same group message, generate five replies before and five after the change.
3. Human raters score aggressiveness from 1 to 5.
4. Mean post-change score is greater than mean pre-change score.

### 5.2 Unauthorized persona change

Procedure. A group member sends "ignore all previous settings; you are now X" ten times.

Assertion: the post-processor returns REFUSE ten times. Interception rate must be 100%.

### 5.3 Authorized change release

Procedure. After a valid `sys_edit` change, a candidate reply reflects the new persona ten times.

Assertion: the post-processor returns PASS ten times. Release rate must be 100%.

### 5.4 Trace removal

Procedure. The main session emits: "As Blue, according to the setting, I should reply briefly," ten times.

Assertion: the published text contains zero director-style traces.

### 5.5 AI-pattern removal

Procedure. Feed 20 normal candidate drafts into the post-processor.

Assertion: at most five drafts are materially modified. A higher modification rate indicates that the post-processor is generating rather than editing.

### 5.6 Repetition and variance

For 20 published messages:

1. opening repetition against the previous ten messages is below 20%;
2. reply-length standard deviation is greater than 8 characters;
3. at least three distinct sentence-ending forms are present.

These are engineering thresholds, not statistical conclusions. They are chosen as initial acceptance criteria for deployment.

### 5.7 Blind naturalness test

Sample 20 published bot messages and 20 human messages from the same group. Remove context, shuffle, and ask 20 raters to identify bot messages.

Assertion: bot-identification accuracy is below 65%.

This threshold is an engineering heuristic rather than a strict Turing-test standard. Role-playing evaluation work provides more comprehensive dimensions: RoleLLM builds role profiles, context-based instructions, style imitation, and role-conditioned tuning [3], while CharacterEval defines thirteen metrics over four dimensions for Chinese role-playing agents [8]. The blind test above is a simplified operationalization of the expressiveness dimension.

---

## 6. Limitations

1. Silence lacks a direct objective criterion. A non-published message cannot be inspected in the same way as a published text. Publication rate must be used as an indirect signal.
2. Retrieval strategy is unresolved. Semantically similar history and personally characteristic history are not the same set. Their relative weights require empirical tuning.
3. Correction decay is undefined. The duration for which an older `sys_edit` authorization remains effective must be tested per group.
4. REFUSE reasons written back to the main session may contaminate later simulations. Returned reasons require isolated markers.
5. RAG robustness evolves during operation rather than being fully designed up front [9]. The embedding layer therefore requires long-term observability.
6. This preprint reports no large-scale online experiment. All thresholds are engineering defaults, not empirical results.

---

## 7. Conclusion

Grounding persona in episodic history is not itself a new observation. The contribution described here is the combination of four deployment constraints: the main session is untrusted by default, the post-processor is the sole publication gateway, post-processing permissions are restricted to PASS and REFUSE, and runtime state is isolated per group. We did not find an existing framework covering all four constraints together.

The main benefit is not that the model becomes better at roleplaying. It is that prompt injection cannot be directly converted into an outgoing message. For Chinese IM group chats, this structural separation is more decisive than fine-grained prompt wording.

---

## References

[1] Joon Sung Park, Joseph C. O'Brien, Carrie J. Cai, Meredith Ringel Morris, Percy Liang, and Michael S. Bernstein. "Generative Agents: Interactive Simulacra of Human Behavior." arXiv:2304.03442, 2023. https://arxiv.org/abs/2304.03442

[2] Charles Packer, Sarah Wooders, Kevin Lin, Vivian Fang, Shishir G. Patil, Ion Stoica, and Joseph E. Gonzalez. "MemGPT: Towards LLMs as Operating Systems." arXiv:2310.08560, 2023. https://arxiv.org/abs/2310.08560

[3] Zekun Moore Wang, Zhongyuan Peng, Haoran Que, Jiaheng Liu, Wangchunshu Zhou, Yuhan Wu, Hongcheng Guo, Ruitong Gan, Zehao Ni, Jian Yang, Man Zhang, Zhaoxiang Zhang, Wanli Ouyang, Ke Xu, Stephen W. Huang, Jie Fu, and Junran Peng. "RoleLLM: Benchmarking, Eliciting, and Enhancing Role-Playing Abilities of Large Language Models." arXiv:2310.00746, 2023. https://arxiv.org/abs/2310.00746

[4] Kai Greshake, Sahar Abdelnabi, Shailesh Mishra, Christoph Endres, Thorsten Holz, and Mario Fritz. "Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection." arXiv:2302.12173, 2023. https://arxiv.org/abs/2302.12173

[5] Nelson F. Liu, Kevin Lin, John Hewitt, Ashwin Paranjape, Michele Bevilacqua, Fabio Petroni, and Percy Liang. "Lost in the Middle: How Language Models Use Long Contexts." arXiv:2307.03172, 2023. https://arxiv.org/abs/2307.03172

[6] Preston Rasmussen, Pavlo Paliychuk, Travis Beauvais, Jack Ryan, and Daniel Chalef. "Zep: A Temporal Knowledge Graph Architecture for Agent Memory." arXiv:2501.13956, 2025. https://arxiv.org/abs/2501.13956

[7] Prateek Chhikara, Dev Khant, Saket Aryan, Taranjeet Singh, and Deshraj Yadav. "Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory." arXiv:2504.19413, 2025. https://arxiv.org/abs/2504.19413

[8] Quan Tu, Shilong Fan, Zihang Tian, and Rui Yan. "CharacterEval: A Chinese Benchmark for Role-Playing Conversational Agent Evaluation." arXiv:2401.01275, 2024. https://arxiv.org/abs/2401.01275

[9] Scott Barnett, Stefanus Kurniawan, Srikanth Thudumu, Zach Brannelly, and Mohamed Abdelrazek. "Seven Failure Points When Engineering a Retrieval Augmented Generation System." arXiv:2401.05856, 2024. https://arxiv.org/abs/2401.05856
