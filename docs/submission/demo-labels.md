# Demo and video labels (AX-AI-06)

Captions to put on screen whenever a feature appears in the SUB-02 video or a recorded demo. They follow the
[evidence ledger](evidence-ledger.md); if a feature's ledger row changes, change its caption here in the same commit.
After recording, write the timestamp into the ledger's Demo column for each feature shown.

## Rules

1. Anything shown from Tayeb's mock screens carries **"Prototype screen, mock data"** for the whole time it is visible.
2. Anything run from an eval script rather than the app carries **"Standalone test run, not the full app"**.
3. Every synthetic panel number carries **"Simulated panel, not real customers"**.
4. Never show or say any item on the ledger's "Never claim" list.
5. Show the real refusal, warning or failure if it happens; do not cut to a better take without saying so.

## Captions by feature

| Feature | Caption (English) | Caption (Bangla) |
|---|---|---|
| Research workflow and brief | Standalone test run on real models; not yet running inside the app | মডেলে আলাদা পরীক্ষামূলক রান; এখনো অ্যাপের ভেতরে চলছে না |
| Synthetic persona panel | Simulated panel, not real customers | সিমুলেটেড প্যানেল, বাস্তব গ্রাহক নয় |
| Critic catching a fake citation | Measured: 20/20 planted fabrications caught on one test set | পরিমাপ: একটি পরীক্ষা সেটে ২০/২০ বানানো দাবি ধরা পড়েছে |
| Customer map (graph) | Built and tested locally; not deployed | স্থানীয়ভাবে তৈরি ও পরীক্ষিত; ডিপ্লয় করা হয়নি |
| Graph RAG | Built; not yet shown to improve search | তৈরি; সার্চ উন্নত করে কিনা এখনো প্রমাণিত নয় |
| Lakehouse history / compare | Built and tested locally; not deployed | স্থানীয়ভাবে তৈরি ও পরীক্ষিত; ডিপ্লয় করা হয়নি |
| MCP tools | Tested locally with a test client; not yet served by the app | টেস্ট ক্লায়েন্টে স্থানীয়ভাবে পরীক্ষিত; অ্যাপ থেকে এখনো চালু নয় |
| Simulation-quality warnings | About the simulated panel only | শুধু সিমুলেটেড প্যানেল সম্পর্কে |
| Simulated interview | Standalone test run; simulated persona, not a real person | আলাদা পরীক্ষামূলক রান; সিমুলেটেড পারসোনা, বাস্তব মানুষ নয় |
| Any app screen | Prototype screen, mock data | প্রোটোটাইপ স্ক্রিন, নমুনা ডেটা |

The Bangla captions need a check by a native speaker on the team before recording.
