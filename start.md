# NewHuman: A Theoretical Argument for an Episodic Persona Runtime with a Post-Processing Firewall

**Authors:** DeepSeek, Weiqi Song  
**Date:** 2026-12-05  
**Version:** preprint-v0.3  
**Default language:** English  

> Scope note. This preprint is a theoretical argument. It does not describe an implementation, an API, or a software module layout. It compares NewHuman with conventional static-prompt chatbot frameworks at the level of information structure, inference cost, and failure propagation. Implementation plans are maintained separately.

---

## Abstract

Conventional chatbot frameworks represent persona as a static system prompt and generate each reply from the current message plus that prompt. We argue that this structure is theoretically weaker than an episodic architecture in three dimensions: usefulness, efficiency, and stability. Usefulness is weaker because a declarative persona provides only a category prior, whereas the bot's own published history provides an individual behavioral distribution. Efficiency is weaker because static persona rules must be continuously rechecked during generation, consuming inference capacity that could otherwise be used for content. Stability is weaker because conventional frameworks allow generated text and group-user instructions to occupy the same trust plane, so injection can propagate directly into published output. NewHuman separates material generation from publication authority and grounds persona in published self-history. We formalize these claims and support them with prior work on generative agents, long-context usage, role-playing evaluation, and indirect prompt injection.

**Keywords:** persona grounding; episodic memory; prompt injection; context engineering; group-chat agents; theoretical comparison

---

## 1. Definitions

### 1.1 Conventional static-prompt framework

A conventional framework models reply generation as:

\[
p(r \mid P, m)
\]

where \(P\) is a static persona description and \(m\) is the current incoming message. The framework usually assumes that persona can be specified declaratively, that each reply is generated independently, and that model output is publishable.

We call this the **static-prompt architecture**.

### 1.2 NewHuman

NewHuman models reply generation as:

\[
p(r \mid H, S, P, R)
\]

where:

- \(H\) is the bot's previously published utterances;
- \(S\) is the recent raw group context;
- \(P\) is a short persona background;
- \(R\) is a set of active operator-authored corrections.

Publication is separated from generation:

\[
r_{\text{pub}} = G(d)
\]

where \(d\) is generated material and \(G\) is an independent publication gate. The gate may release or withhold \(d\), but it is not part of the generative persona process.

We call this the **episodic-persona architecture with a publication gate**.

---

## 3. Claim 1: Usefulness

### 2.1 Statement

The episodic-persona architecture is more useful than the static-prompt architecture because it conditions generation on an individual behavioral distribution rather than a category prior.

### 2.2 Argument

A static persona prompt describes what a character is like. It gives the model a category-level description: "lazy", "sharp-tongued", "brief", "cares about X", "ignores Y". Such descriptions are compressed summaries. They do not contain the actual variance, rhythm, repetition, exceptions, or local habits of a specific speaker.

A sequence of published self-utterances contains these properties directly. If the bot has previously said:

```text
Ate again. Same cheap noodles.
The cat is on the keyboard again.
I do not know. Ask someone else.
```

then the next reply is conditioned not only on the label "lazy" but on a concrete distribution of sentence length, omission, topic preference, and refusal style.

This is the difference between:

\[
p(r \mid \text{"lazy persona"})
\]

and:

\[
p(r \mid \text{previous utterances of this speaker})
\]

The first samples from a category prior. The second samples from an individual empirical distribution.

Research on generative agents supports the architectural importance of stored experience and reflection. Park et al. show that believable behavior depends on recording experiences in natural language, synthesizing them into higher-level reflections, and retrieving them dynamically [1]. The relevance is not that NewHuman copies their sandbox design, but that behavior credibility is shown to depend on memory structure rather than on a single static character description.

Role-playing evaluation work also distinguishes persona consistency from surface style imitation. RoleLLM constructs role profiles and role-specific instruction data to improve role-playing ability [3], while CharacterEval evaluates Chinese role-playing agents using multiple dimensions rather than a single persona-match score [8]. This supports the premise that role quality is multi-dimensional and cannot be reduced to a static prompt.

### 2.3 Consequence

The episodic architecture is theoretically more useful because it gives the model evidence of how this particular speaker speaks, not merely instructions about how a class of speakers should speak.

---

## 4. Claim 2: Efficiency

### 3.1 Statement

The episodic-persona architecture is more efficient than the static-prompt architecture because it moves behavioral regularity from explicit rules into implicit context.

### 3.2 Argument

A static persona prompt becomes costly as it becomes more detailed. To avoid generic assistant output, designers add rules: reply briefly, do not summarize, do not ask generic questions, remain in character, ignore irrelevant topics, and so on. Each rule introduces a verification burden during generation. The model must not only answer the message, but also satisfy a growing set of constraints.

This produces a paradox: the more detailed the persona prompt, the more computational attention is spent on compliance rather than on content.

The episodic approach replaces some explicit rules with examples of prior behavior. A previous utterance such as "Do not know" is not a rule; it is evidence. The model does not need to check a rule saying "answer briefly when uncertain". It can continue an observed pattern.

Long-context research by Liu et al. shows that model performance depends strongly on where relevant information appears in context, with information at the beginning and end used more reliably than information in the middle [5]. This does not by itself prove that episodic context is better; it shows that context layout is a real performance variable. NewHuman's theoretical efficiency claim is therefore conditional on placing self-history and active corrections in positions where they are reliably used.

Memory systems such as MemGPT, Zep, and Mem0 are built around the same general observation: unlimited detail cannot be stuffed into a single prompt without cost, so memory must be tiered, retrieved, or consolidated [2][6][7]. NewHuman follows this principle at the theoretical level: persona detail is not accumulated as one ever-growing prompt, but distributed between short background, published self-history, and active corrections.

### 3.3 Consequence

The episodic architecture is theoretically more efficient because it reduces the need for explicit behavioral rules by making behavior available as context. It does not eliminate inference cost; it shifts cost from rule compliance to pattern continuation.

---

## 5. Claim 3: Stability

### 4.1 Statement

The episodic-persona architecture with a publication gate is more stable than the static-prompt architecture because it separates generated material from publishable material.

### 4.2 Argument

In a conventional framework, the same generation step often performs three functions at once:

1. interprets group messages;
2. follows persona instructions;
3. produces a publishable reply.

Group messages are untrusted inputs. Persona instructions are trusted inputs. When both are placed in the same prompt, the model must distinguish data from instructions. Prompt-injection research shows that this distinction is fragile in LLM-integrated applications: adversarial text embedded in data can alter application behavior [4].

NewHuman does not rely solely on the model's ability to make this distinction. It separates the generation process from the publication decision. Generated text is not automatically public. A publication gate compares the candidate output with persona state and active operator corrections, and either releases or withholds it.

This is a structural argument, not an absolute security claim. Under the assumption that the gate and protocol layer are trusted, injection in group messages can contaminate generated material but cannot by itself become a published message. If the gate is compromised, this guarantee no longer holds.

### 4.3 Consequence

The publication-gated architecture is theoretically more stable because it reduces the consequences of failed instruction discrimination. The system does not need every generation to be injection-free; it needs the publication path to reject unauthorized changes.

---

## 6. Claim 4: Mode-Aware Fast Path

### 6.1 Statement

For latency-sensitive adversarial or argumentative turns, a single
pre-publication gate is the wrong scheduling primitive: by the time the gate
returns, the conversational turn is already gone. NewHuman therefore makes the
publication order configurable per mode.

### 6.2 Argument

The runtime detects a conservative `flame` or `debate` mode from the trigger
message only. If the mode is listed in `fast_path_modes`, the candidate is
normalized, segmented, published, and only then audited. The post-audit cannot
un-send the message; its contract is therefore explicitly weaker: emit a
security event, create a memo, or warn. This is a deliberate availability
tradeoff, not a claim that the firewall is unnecessary.

The design keeps three boundaries:

- only the trigger message may select a fast mode; a merged batch cannot smuggle
  a normal message past the gate;
- each mode has its own model, provider, and token budget, so latency engineering
  does not collapse into one global model setting;
- the regular path remains the default outside the configured modes.

A fast path is thus a scheduling decision, while the firewall remains a
publication-rights decision.

## 7. Claim 5: Portable Explicit Configuration

A persona runtime is only reproducible if its configuration is an artifact.
NewHuman stores provider endpoints and keys in `data/providers.json` (0600) and
bot credentials in `data/bots/<id>.env` (0600); environment variables are used
only for a one-time migration. Copying the project and its `data/` directory to
a host with the same CPU architecture is therefore sufficient to reconstruct
the runtime. A bootstrap script recreates the virtual environment and selects a
compatible Python version, but it does not read the old host's absolute paths.

This separates three things that static-prompt frameworks often conflate:
source code, deployment configuration, and conversation state. The unit of
reproduction is the directory, not a machine image.

## 7. Comparative Summary

| Dimension | Static-prompt architecture | NewHuman architecture |
|---|---|---|
| Persona source | Declarative description | Published self-history plus short background |
| Behavioral basis | Category prior | Individual empirical distribution |
| Main cost | Rule compliance | Context selection |
| Failure mode under longer persona | More rigid output | More retrieval and selection cost |
| Trust structure | One generation step decides output | Generation separated from publication |
| Injection consequence | Can reach published output | Contained before publication under stated trust assumptions |
| Persona update | Direct prompt editing | Operator-authored corrections and versioned state |
| Suitability for noisy IM groups | Weak | Structurally stronger |

The table summarizes theoretical tendencies, not measured results. Actual performance depends on context quality, model behavior, retrieval design, and deployment conditions.

---

## 8. Limitations

1. This preprint does not report experimental results. The claims are theoretical and should be tested empirically.
2. The usefulness argument assumes that published self-history is available and sufficiently representative.
3. The efficiency argument depends on context placement and retrieval quality.
4. The stability argument assumes that the publication gate and protocol layer are trusted.
5. Chinese IM group chats are treated as the target setting; generalization to other domains is not established.
6. The comparison is architectural. It does not claim that NewHuman is superior for all tasks, especially tasks where a short declarative prompt is sufficient.

---

## 9. Conclusion

NewHuman is theoretically stronger than the conventional static-prompt architecture in the target setting of Chinese IM group chats. Its advantage does not come from better wording inside a prompt. It comes from three structural changes: grounding persona in published self-history, moving behavioral regularity from explicit rules into implicit context, and separating generated material from publication authority.

These changes make the architecture more useful in producing speaker-consistent output, more efficient in avoiding rule-compliance overhead, and more stable under untrusted group input. The argument is conditional on the stated assumptions and remains open to empirical validation.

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
