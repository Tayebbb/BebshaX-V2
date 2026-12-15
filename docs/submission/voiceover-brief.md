# BebshaX: project brief for the voiceover agent

You are writing the voiceover for a demo video of BebshaX. This file has everything you need: the idea, the features, what is on each screen, and what you may and may not claim.

**Hard limits**

- The video must be **181 seconds or shorter**. Aim for about 400 English words, or fewer in Bangla, to leave pauses.
- The app in the video runs on **seeded sample data**. Say so once, early. The event disqualifies simulated results presented as real performance.
- Say the name as "BebshaX". It comes from the Bangla word ব্যবসা, "business".

## 1. The idea

**One sentence:** BebshaX is a Bangla and English research copilot that helps a founder turn one business decision into a brief where every claim is labelled as cited evidence, simulated response or assumption.

**Short version:** A founder asks a question such as "pay per pickup, or a five-day lunch pass?" BebshaX plans the research, checks sources, asks a panel of simulated customers, tests whether the answers hold up, and writes a decision brief. It shows where each claim came from, holds back claims it cannot support, and ends with what to ask real people next.

**What it is not:** It does not measure real demand, predict sales or replace talking to customers. It is the step *before* real research: it helps you decide what to test, with whom, and why.

## 2. The problem

- Early founders often decide price, channel or hiring on a guess. The cost shows up later.
- Proper customer research is slow and expensive for a small business.
- A general chatbot answers confidently but can mix facts, opinions and inventions, with no way to tell them apart.

**Who it is for:** early-stage founders and small-business owners, starting in Bangladesh. Later: incubators that run founder cohorts, and agencies doing early research for clients.

## 3. How it works

| Step | What the founder does | What BebshaX does |
|---|---|---|
| 1. Frame the decision | Describes the business, the question and one to three options | Turns it into a clear, testable question |
| 2. Approve the plan | Reviews, edits and approves | Proposes hypotheses, panel, questions, source searches and an estimated usage. Nothing runs before approval |
| 3. Review sources | Watches progress, can leave the page | Searches the sources, asks each simulated customer separately, calculates ranges, then checks every claim |
| 4. Read the brief | Reads, traces claims, plans the next real test | Publishes supported claims and lists the withheld ones |

### The claim labels (the heart of the product)

- **Sources (evidence):** linked to an exact passage in a source.
- **Synthetic:** came from simulated customers, never from a real person.
- **Assumption:** something the plan takes for granted and that still needs checking.
- **Alarm:** a warning on a claim that is unsupported or contradicted. It is a warning, not a fourth kind of claim.

## 4. Three things that make it different

1. **A brief you can check.** Each claim links to its source or panel record. A claim that cannot be supported is kept out of the findings and shown as withheld.
2. **It tests its own simulation.** Questions are asked again reworded and reordered. Results show a range rather than one confident number, and a verdict: stable, fragile or inconclusive.
3. **The founder stays in control.** The plan is editable, approval comes first, progress is visible, and usage has a limit.

## 5. The sample decisions on screen

Both are fictional.

- **English, "Mirpur office lunch pickup":** should a lunch service in Mirpur test a pay-per-pickup price (BDT 130) before offering a five-day pass (BDT 600)?
- **Bangla, "রাজশাহীতে আমের বাক্স সংগ্রহ" (mango box pickup in Rajshahi):** test a fixed pickup time first, or a two-hour window?

What the English sample brief shows:

- **Sources, supported:** the counter holds a reservation for 15 minutes, then releases it.
- **Synthetic, stable:** an average score from 8 simulated customers, with its range.
- **Assumption, partly supported:** customers can reach the counter during opening hours.
- **Withheld, contradicted:** the study assumed reservations were held until closing, but the source says 15 minutes.
- **Withheld, unsupported:** a claim about late pickups that has no source.
- **Next step:** ask five possible customers to describe their actual trip to the pickup point.

The two withheld claims are the strongest moment in the video: the product refuses to present something it cannot support.

## 6. Suggested shots

Base address: `http://127.0.0.1:5173`. Times are a suggestion and total 175 seconds.

| Time | Open | Show | Point to make |
|---|---|---|---|
| 0:00–0:20 | `/` | Landing page hero, then the problem section | Founders guess, and guesses are expensive |
| 0:20–0:30 | `/` | Four steps and the decision diagram | What BebshaX is, in one sentence. Say this is a prototype with sample data |
| 0:30–0:55 | `/studies/new?role=founder` | The four-step wizard | One question per step, up to three options |
| 0:55–1:15 | `/decisions?role=founder`, then **Start the analysis** on the Mirpur decision | Editable research plan, estimate, **Approve and run the analysis**, then the confirmation box with the usage limits | Nothing runs until the founder approves |
| 1:15–1:35 | The analysis page that opens | Workflow diagram, usage, panel members, one simulated customer | Simulated customers, always labelled, each answering separately |
| 1:35–2:15 | `/runs/run_DemoEN/brief?role=judge` | Recommendation card, labels, range chart, withheld claims | Every claim is labelled, and unsupported ones are withheld |
| 2:15–2:30 | `/runs/run_DemoEN/evidence?role=judge` | Click a claim to see its record | Trace any claim to its source |
| 2:30–2:42 | `/runs/run_DemoBN/brief?role=judge`, then the language button | The Bangla brief | The same product, fully in Bangla |
| 2:42–2:55 | `/about` | How the system stays honest, limits | Closing line |

Other features you can mention if there is time: attaching a link or file as a source, downloading the brief as Markdown, replaying a finished analysis, dark and light themes, a read-only Judge view, and a clear stop when an analysis exceeds its usage limit (`/runs/run_DemoBudget?role=judge`).

## 7. What is real today

| Part | Status | How to describe it |
|---|---|---|
| The web app | Works on seeded sample data in the browser. Not connected to the backend | "Our working prototype, shown with sample data" |
| The AI research workflow | Built, and run on real models through separate test scripts. Not yet running inside the app | "Our AI workflow, tested separately on real models" |
| Both connected and deployed | Not done | "Next, we connect the two" |

### Measured results you may quote

Include the condition each time.

- The fact-checking step caught **20 of 20 planted false claims** and kept **15 of 15 true ones**, on one test set.
- The safety check decided **27 of 27** policy test cases as expected.
- The full workflow covered every option in **8 of 8** test studies, against **4 of 8** for a single prompt. Do not present this as better overall: the single prompt gave more varied panel answers.

### Never say

- That it measures, predicts or proves demand, sales or willingness to pay.
- That simulated customers are real people, or represent Bangladesh. The planned customer data is from Bengali-speaking India and is a stand-in.
- That the app on screen is running live AI, is deployed, or is in production.
- That it has users, customers, testimonials or revenue.
- That the simulated panel is more diverse than a chatbot's, or that the knowledge-graph search improves results. Our tests did not show either.
- Any score on screen as if it were a finding. The numbers in the app are sample data.

### On-screen captions

- Any app screen: **"Prototype screen, mock data"** / **"প্রোটোটাইপ স্ক্রিন, নমুনা ডেটা"**
- Panel results: **"Simulated panel, not real customers"** / **"সিমুলেটেড প্যানেল, বাস্তব গ্রাহক নয়"**
- Measured results: **"Standalone test run, not the full app"**

More captions are in [demo-labels.md](demo-labels.md).

## 8. Tone and lines

Calm, plain and confident. Speak to a founder, not an engineer. Use "simulated customers", "decision brief", "sources" and "options". Avoid "agents", "LLM", "RAG", "bootstrap" and "pipeline".

Lines you can use or adapt:

- "You are guessing, and the guess is expensive."
- "Ask one clear question. Compare up to three options."
- "Every claim tells you where it came from."
- "When it can't support a claim, it doesn't hide it. It holds it back and tells you why."
- "BebshaX doesn't replace your customers. It helps you know what to ask them."

## 9. Your task

Write a voiceover script that follows the shots in section 6. For each shot give the time range, the spoken words and the caption. Keep the total under 181 seconds, state early that the app uses sample data, and follow every rule in section 7.
