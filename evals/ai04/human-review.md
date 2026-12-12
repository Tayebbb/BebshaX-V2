# AI-04 independent human plan review

Reviewer: ____________________    Review date: ____________________

Read the original decision question, context and scenarios before scoring the plan. Score each criterion 0 (unmet), 1 (partially met) or 2 (met). Record a reason for deductions. Preserve the generated plan as evidence.

| Criterion | Award 2 when |
|---|---|
| Hypotheses relevant | They state testable beliefs tied to the founder’s decision. |
| Questions answer the decision | The questions distinguish the scenarios on factors relevant to the decision. |
| No leading questions | Wording and response choices are neutral. |
| Evidence queries specific | Searches identify the relevant topic and market. |
| Estimate present | The published plan contains both call and token estimates. |

The roadmap quality gate requires a mean of at least 7/10 across G1–G8 and zero schema failures, checked separately against the LIVE run. Review the three Bangla variants separately and report their scores without weighting the eight-study mean.

G1–G8 mean: ______ / 10    Schema failures: ______    Decision: ______    Reviewer sign-off: ______

## G1 · Skincare subscription price

Should our Dhaka skincare subscription box launch at 1,200 taka or 1,800 taka per month?

Monthly box of locally made moisturisers and sunscreen for women in Dhaka. Cosmetic products only; we make no medical claims.

- A: 1,200 taka per month · Three products per box, standard packaging.
- B: 1,800 taka per month · Five products per box, gift packaging and a free pouch.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Customers prefer the 1,200 taka option due to its lower price."
    },
    {
      "id": "h2",
      "text": "Customers perceive the 1,800 taka option as offering better value due to more products and premium packaging."
    },
    {
      "id": "h3",
      "text": "The inclusion of a free pouch in the 1,800 taka option significantly influences customer preference."
    },
    {
      "id": "h4",
      "text": "Price sensitivity is a major factor in the decision-making process for skincare subscriptions."
    },
    {
      "id": "h5",
      "text": "Customers are willing to pay more for premium packaging and additional products."
    },
    {
      "id": "h6",
      "text": "The target market in Dhaka values locally made skincare products."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Dhaka, Bangladesh",
      "age_min": 20,
      "age_max": 40,
      "occupation_keywords": [
        "working professional",
        "student",
        "homemaker"
      ]
    },
    "query_text": "Women aged 20-40 in Dhaka interested in skincare products"
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How likely are you to choose this subscription box based on its price? (1 = Very unlikely, 5 = Very likely)",
      "kind": "LIKERT5",
      "paraphrase": "Considering the price, how likely are you to select this subscription box? (1 = Very unlikely, 5 = Very likely)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "Do you think this subscription box offers good value for the price?",
      "kind": "CHOICE",
      "options": [
        "Yes",
        "No",
        "Not sure",
        "None of these"
      ],
      "paraphrase": "In your opinion, does this subscription box provide good value for its cost?"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "How important is the inclusion of a free pouch in your decision to choose this subscription? (1 = Not important at all, 5 = Very important)",
      "kind": "LIKERT5",
      "paraphrase": "To what extent does the free pouch influence your choice of this subscription? (1 = Not important at all, 5 = Very important)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "How sensitive are you to the price when considering a skincare subscription? (1 = Not sensitive at all, 5 = Very sensitive)",
      "kind": "LIKERT5",
      "paraphrase": "When choosing a skincare subscription, how much does the price affect your decision? (1 = Not sensitive at all, 5 = Very sensitive)"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "Would you be willing to pay more for additional products and premium packaging?",
      "kind": "CHOICE",
      "options": [
        "Yes",
        "No",
        "Not sure",
        "None of these"
      ],
      "paraphrase": "Are you open to spending more for extra products and better packaging?"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "How important is it to you that the skincare products are locally made? (1 = Not important at all, 5 = Very important)",
      "kind": "LIKERT5",
      "paraphrase": "To what degree do you value locally made skincare products? (1 = Not important at all, 5 = Very important)"
    }
  ],
  "evidence_queries": [
    "Dhaka skincare subscription box prices",
    "Consumer preferences for skincare products in Dhaka",
    "Impact of packaging on consumer choice in Bangladesh",
    "Price sensitivity in the Dhaka cosmetics market",
    "Popularity of locally made skincare products in Dhaka",
    "Comparison of skincare subscription services in Bangladesh"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "What factors make the 1,200 taka option more appealing to you?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h2",
      "text": "What aspects of the 1,800 taka option do you consider valuable?"
    },
    {
      "id": "p3",
      "hypothesis_id": "h4",
      "text": "Can you describe how price influences your decision when choosing a subscription?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G2-bn · বয়স্কদের সঙ্গী সেবা

আমাদের বয়স্ক সঙ্গী সেবা কি বাসায় গিয়ে দেখা করার মাধ্যমে শুরু করব, নাকি অ্যাপ-ভিত্তিক ভিডিও কলের মাধ্যমে?

ঢাকায় ব্যস্ত চাকরিজীবী সন্তানেরা তাদের বয়স্ক বাবা-মায়ের জন্য সঙ্গ ও খোঁজখবর চান। এটি শুধু সঙ্গ দেওয়ার সেবা।

- ক: বাসায় গিয়ে দেখা · প্রশিক্ষিত সঙ্গী সপ্তাহে তিন দিন দুই ঘণ্টা করে আসবেন।
- খ: অ্যাপ-ভিত্তিক · প্রতিদিন ভিডিও কল এবং পরিবারের জন্য সাপ্তাহিক রিপোর্ট।

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "ব্যস্ত চাকরিজীবী সন্তানেরা বাসায় গিয়ে দেখা করার সেবা পছন্দ করবেন।"
    },
    {
      "id": "h2",
      "text": "ব্যস্ত চাকরিজীবী সন্তানেরা অ্যাপ-ভিত্তিক ভিডিও কল সেবা পছন্দ করবেন।"
    },
    {
      "id": "h3",
      "text": "ব্যস্ত চাকরিজীবী সন্তানেরা তাদের বয়স্ক বাবা-মায়ের জন্য সাপ্তাহিক রিপোর্ট পেতে আগ্রহী।"
    },
    {
      "id": "h4",
      "text": "ব্যস্ত চাকরিজীবী সন্তানেরা সঙ্গী সেবার জন্য খরচ করতে ইচ্ছুক।"
    },
    {
      "id": "h5",
      "text": "ব্যস্ত চাকরিজীবী সন্তানেরা সঙ্গী সেবার সময়সূচী নিয়ে সন্তুষ্ট থাকবেন।"
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "ঢাকা",
      "age_min": 28,
      "age_max": 55,
      "occupation_keywords": [
        "চাকরিজীবী",
        "পেশাজীবী"
      ]
    },
    "query_text": "ঢাকায় ব্যস্ত চাকরিজীবী সন্তানেরা যারা তাদের বয়স্ক বাবা-মায়ের জন্য সঙ্গী সেবা চান।"
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "আপনি কি বাসায় গিয়ে দেখা করার সেবা পছন্দ করবেন? (১ = একদম না, ৫ = খুব পছন্দ)",
      "kind": "LIKERT5",
      "paraphrase": "আপনি কি বাসায় গিয়ে দেখা করার সেবা গ্রহণ করতে আগ্রহী? (১ = একদম না, ৫ = খুব আগ্রহী)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "আপনি কি অ্যাপ-ভিত্তিক ভিডিও কল সেবা পছন্দ করবেন? (১ = একদম না, ৫ = খুব পছন্দ)",
      "kind": "LIKERT5",
      "paraphrase": "আপনি কি অ্যাপ-ভিত্তিক ভিডিও কল সেবা গ্রহণ করতে আগ্রহী? (১ = একদম না, ৫ = খুব আগ্রহী)"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "আপনি কি সাপ্তাহিক রিপোর্ট পেতে আগ্রহী? (১ = একদম না, ৫ = খুব আগ্রহী)",
      "kind": "LIKERT5",
      "paraphrase": "আপনি কি সাপ্তাহিক রিপোর্ট পেতে চান? (১ = একদম না, ৫ = খুব চান)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "আপনি কি সঙ্গী সেবার জন্য খরচ করতে ইচ্ছুক?",
      "kind": "CHOICE",
      "options": [
        "হ্যাঁ",
        "না",
        "নিশ্চিত নই",
        "কোনোটিই নয়"
      ],
      "paraphrase": "আপনি কি সঙ্গী সেবার জন্য অর্থ ব্যয় করতে রাজি?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "আপনি কি সঙ্গী সেবার সময়সূচী নিয়ে সন্তুষ্ট থাকবেন? (১ = একদম না, ৫ = খুব সন্তুষ্ট)",
      "kind": "LIKERT5",
      "paraphrase": "আপনি কি সঙ্গী সেবার সময়সূচী মেনে নিতে পারবেন? (১ = একদম না, ৫ = খুব মেনে নিতে পারবেন)"
    }
  ],
  "evidence_queries": [
    "ঢাকায় বয়স্কদের সঙ্গী সেবার খরচ",
    "বাংলাদেশে অ্যাপ-ভিত্তিক সেবা গ্রহণের হার",
    "ঢাকায় বয়স্কদের জন্য সাপ্তাহিক রিপোর্ট সেবার চাহিদা",
    "বাংলাদেশে বয়স্কদের সঙ্গী সেবার জনপ্রিয়তা",
    "ঢাকায় চাকরিজীবী সন্তানেরা বয়স্কদের জন্য সঙ্গী সেবা কিভাবে পছন্দ করেন"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "আপনি কেন বাসায় গিয়ে দেখা করার সেবা পছন্দ করবেন বা করবেন না?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h2",
      "text": "আপনি কেন অ্যাপ-ভিত্তিক ভিডিও কল সেবা পছন্দ করবেন বা করবেন না?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G2 · Elder-care companion service

Should our elder companion service start as in-home visits or as an app-first video-call service?

Adult children in Dhaka who work long hours want company and check-ins for their elderly parents. Non-medical companionship only.

- A: in-home visits · A trained companion visits three times a week for two hours.
- B: app-first · Daily video calls with a companion plus a weekly report to the family.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Customers will prefer in-home visits over video calls for elder companionship."
    },
    {
      "id": "h2",
      "text": "Customers will perceive video calls as more convenient than in-home visits."
    },
    {
      "id": "h3",
      "text": "Customers will believe that in-home visits provide better emotional support than video calls."
    },
    {
      "id": "h4",
      "text": "Customers will find video calls to be more cost-effective than in-home visits."
    },
    {
      "id": "h5",
      "text": "Customers will trust the safety of in-home visits more than video calls."
    },
    {
      "id": "h6",
      "text": "Customers will appreciate the weekly report feature in the video call service."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Dhaka, Bangladesh",
      "age_min": 28,
      "age_max": 55,
      "occupation_keywords": [
        "working professionals",
        "adult children"
      ]
    },
    "query_text": "Working professionals in Dhaka, aged 28-55, seeking elder companionship services for their parents."
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How likely are you to choose in-home visits over video calls for elder companionship? (1 = Very unlikely, 5 = Very likely)",
      "kind": "LIKERT5",
      "paraphrase": "Rate your likelihood of selecting in-home visits instead of video calls for elder companionship. (1 = Very unlikely, 5 = Very likely)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "Which service do you find more convenient for elder companionship?",
      "kind": "CHOICE",
      "options": [
        "In-home visits",
        "Video calls",
        "Both equally",
        "None of these"
      ],
      "paraphrase": "Which option do you consider more convenient for elder companionship?"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "How effective do you think in-home visits are in providing emotional support compared to video calls? (1 = Not effective at all, 5 = Extremely effective)",
      "kind": "LIKERT5",
      "paraphrase": "Evaluate the effectiveness of in-home visits in offering emotional support compared to video calls. (1 = Not effective at all, 5 = Extremely effective)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "Which service do you believe is more cost-effective for elder companionship?",
      "kind": "CHOICE",
      "options": [
        "In-home visits",
        "Video calls",
        "Both equally",
        "None of these"
      ],
      "paraphrase": "Which option do you think offers better cost-effectiveness for elder companionship?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "How much do you trust the safety of in-home visits compared to video calls? (1 = Do not trust at all, 5 = Trust completely)",
      "kind": "LIKERT5",
      "paraphrase": "Rate your trust in the safety of in-home visits versus video calls. (1 = Do not trust at all, 5 = Trust completely)"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "How valuable do you find the weekly report feature in the video call service? (1 = Not valuable at all, 5 = Extremely valuable)",
      "kind": "LIKERT5",
      "paraphrase": "Assess the value of the weekly report feature in the video call service. (1 = Not valuable at all, 5 = Extremely valuable)"
    },
    {
      "id": "q7",
      "hypothesis_id": "h1",
      "text": "What are your main reasons for preferring one service over the other?",
      "kind": "OPEN",
      "paraphrase": "Why do you prefer one elder companionship service over the other?"
    },
    {
      "id": "q8",
      "hypothesis_id": "h3",
      "text": "What aspects of emotional support do you think are better addressed by in-home visits?",
      "kind": "OPEN",
      "paraphrase": "Which elements of emotional support do you believe are better handled by in-home visits?"
    }
  ],
  "evidence_queries": [
    "Elder care service preferences in Dhaka",
    "Cost comparison of in-home visits vs video calls for elder care in Bangladesh",
    "Safety concerns for in-home elder care services in Dhaka",
    "Emotional support effectiveness of in-home visits vs video calls",
    "Convenience of video call services for elder care in Bangladesh",
    "Customer reviews of elder care services in Dhaka",
    "Adoption rates of video call services for elder care in Bangladesh",
    "Importance of weekly reports in elder care services"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "What specific factors influence your preference for in-home visits or video calls?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h5",
      "text": "What safety concerns do you have regarding in-home visits or video calls?"
    },
    {
      "id": "p3",
      "hypothesis_id": "h6",
      "text": "How does the weekly report feature impact your perception of the video call service?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G3 · Smart kettle bundle

Should we sell our smart kettle with a feature bundle at a higher price or as a basic model at a low price?

Electric kettle for urban households. The bundle adds app control, temperature presets and a two-year warranty.

- A: feature bundle · App control, presets and two-year warranty for 4,500 taka.
- B: basic low price · Basic kettle with one-year warranty for 2,200 taka.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Customers prefer the feature bundle over the basic model despite the higher price."
    },
    {
      "id": "h2",
      "text": "The app control feature is a significant factor in the decision to purchase the feature bundle."
    },
    {
      "id": "h3",
      "text": "The two-year warranty in the feature bundle is more appealing than the one-year warranty in the basic model."
    },
    {
      "id": "h4",
      "text": "Price sensitivity is a major factor in choosing the basic model over the feature bundle."
    },
    {
      "id": "h5",
      "text": "Temperature presets are a valued feature in the smart kettle bundle."
    },
    {
      "id": "h6",
      "text": "Urban households are willing to pay more for additional features in household appliances."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "bn_in_proxy",
      "age_min": 22,
      "age_max": 50,
      "occupation_keywords": [
        "urban",
        "household",
        "technology",
        "appliance"
      ]
    },
    "query_text": "Urban adults in Bangladesh interested in household technology and appliances."
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How likely are you to choose this offer over the other option? (1: Very unlikely, 5: Very likely)",
      "kind": "LIKERT5",
      "paraphrase": "What is the likelihood that you would select this offer instead of the other one? (1: Very unlikely, 5: Very likely)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "How important is app control in your decision to purchase this offer? (1: Not important at all, 5: Extremely important)",
      "kind": "LIKERT5",
      "paraphrase": "To what extent does app control influence your decision to buy this offer? (1: Not important at all, 5: Extremely important)"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "How much does the warranty length affect your choice between these offers? (1: Not at all, 5: A great deal)",
      "kind": "LIKERT5",
      "paraphrase": "To what degree does the duration of the warranty impact your decision between these offers? (1: Not at all, 5: A great deal)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "Which factor is most important in your decision to purchase?",
      "kind": "CHOICE",
      "options": [
        "Price",
        "Features",
        "Warranty",
        "Brand",
        "None of these"
      ],
      "paraphrase": "What is the primary factor influencing your purchase decision?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "How valuable are temperature presets to you in this offer? (1: Not valuable at all, 5: Extremely valuable)",
      "kind": "LIKERT5",
      "paraphrase": "How much do you value temperature presets in this offer? (1: Not valuable at all, 5: Extremely valuable)"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "Are you willing to pay more for additional features in household appliances?",
      "kind": "CHOICE",
      "options": [
        "Yes",
        "No",
        "Depends on the features",
        "None of these"
      ],
      "paraphrase": "Would you consider paying a higher price for extra features in household appliances?"
    }
  ],
  "evidence_queries": [
    "Smart kettle prices in Dhaka, Bangladesh",
    "Consumer reviews of smart kettles with app control",
    "Warranty preferences for household appliances in Bangladesh",
    "Price sensitivity of urban households in Bangladesh",
    "Popularity of temperature presets in electric kettles",
    "Consumer willingness to pay for smart home features in Bangladesh"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "What specific features make you prefer one offer over the other?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h4",
      "text": "Can you explain why price is or isn't a major factor in your decision?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G4-bn · ক্লাউড কিচেন লাঞ্চ বক্স

ঢাকার অফিসকর্মীদের জন্য আমাদের লাঞ্চ বক্স মাসিক সাবস্ক্রিপশন হিসেবে চালু করব, নাকি প্রতি-খাবার পেমেন্টে?

গুলশান ও মতিঝিলের অফিসকর্মীদের জন্য ঘরোয়া ভাতের খাবার, দুপুর ১টার মধ্যে পৌঁছে দেওয়া হয়।

- ক: মাসিক সাবস্ক্রিপশন · মাসে ২২টি লাঞ্চ ৩,৫০০ টাকায়, আগাম পরিশোধ।
- খ: প্রতি-খাবার পেমেন্ট · প্রতি খাবার ১৫০ টাকা, একই দিনে সকাল ১০টার মধ্যে অর্ডার।

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "অফিসকর্মীরা মাসিক সাবস্ক্রিপশন পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করতে বেশি আগ্রহী।"
    },
    {
      "id": "h2",
      "text": "অফিসকর্মীরা প্রতি-খাবার পেমেন্ট পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করতে বেশি আগ্রহী।"
    },
    {
      "id": "h3",
      "text": "অফিসকর্মীরা লাঞ্চ বক্স সেবার মূল্যকে সেবার মানের সাথে সামঞ্জস্যপূর্ণ মনে করেন।"
    },
    {
      "id": "h4",
      "text": "অফিসকর্মীরা লাঞ্চ বক্স সেবার সময়মত ডেলিভারি নিয়ে সন্তুষ্ট।"
    },
    {
      "id": "h5",
      "text": "অফিসকর্মীরা লাঞ্চ বক্স সেবার খাবারের মান নিয়ে সন্তুষ্ট।"
    },
    {
      "id": "h6",
      "text": "অফিসকর্মীরা লাঞ্চ বক্স সেবার সাবস্ক্রিপশন বা প্রতি-খাবার পেমেন্ট পদ্ধতির নমনীয়তা নিয়ে সন্তুষ্ট।"
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Dhaka, Bangladesh",
      "age_min": 22,
      "age_max": 45,
      "occupation_keywords": [
        "office worker",
        "corporate employee"
      ]
    },
    "query_text": "ঢাকার অফিসকর্মী, গুলশান ও মতিঝিলে কাজ করেন, ২২-৪৫ বছর বয়সী"
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "আপনি কি মনে করেন যে মাসিক সাবস্ক্রিপশন পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করা আপনার জন্য সুবিধাজনক হবে? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)",
      "kind": "LIKERT5",
      "paraphrase": "মাসিক সাবস্ক্রিপশন পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করা আপনার জন্য কতটা সুবিধাজনক হবে বলে আপনি মনে করেন? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "আপনি কি মনে করেন যে প্রতি-খাবার পেমেন্ট পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করা আপনার জন্য সুবিধাজনক হবে? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)",
      "kind": "LIKERT5",
      "paraphrase": "প্রতি-খাবার পেমেন্ট পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করা আপনার জন্য কতটা সুবিধাজনক হবে বলে আপনি মনে করেন? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "এই সেবার মূল্য কি আপনি সেবার মানের সাথে সামঞ্জস্যপূর্ণ মনে করেন?",
      "kind": "CHOICE",
      "options": [
        "হ্যাঁ",
        "না",
        "নিশ্চিত নই",
        "কোনোটিই নয়"
      ],
      "paraphrase": "আপনার কি মনে হয় এই সেবার মূল্য সেবার মানের সাথে সামঞ্জস্যপূর্ণ?"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "আপনি কি লাঞ্চ বক্স সেবার সময়মত ডেলিভারি নিয়ে সন্তুষ্ট?",
      "kind": "CHOICE",
      "options": [
        "হ্যাঁ",
        "না",
        "মাঝে মাঝে",
        "কোনোটিই নয়"
      ],
      "paraphrase": "লাঞ্চ বক্স সেবার সময়মত ডেলিভারি নিয়ে আপনি কি সন্তুষ্ট?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "লাঞ্চ বক্স সেবার খাবারের মান নিয়ে আপনি কতটা সন্তুষ্ট? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)",
      "kind": "LIKERT5",
      "paraphrase": "আপনি লাঞ্চ বক্স সেবার খাবারের মান নিয়ে কতটা সন্তুষ্ট? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "সাবস্ক্রিপশন বা প্রতি-খাবার পেমেন্ট পদ্ধতির নমনীয়তা নিয়ে আপনি কতটা সন্তুষ্ট? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)",
      "kind": "LIKERT5",
      "paraphrase": "আপনি সাবস্ক্রিপশন বা প্রতি-খাবার পেমেন্ট পদ্ধতির নমনীয়তা নিয়ে কতটা সন্তুষ্ট? (১ = একদমই না, ৫ = সম্পূর্ণভাবে)"
    }
  ],
  "evidence_queries": [
    "ঢাকায় ক্লাউড কিচেন লাঞ্চ বক্স সেবার দাম",
    "ঢাকায় অফিসকর্মীদের জন্য জনপ্রিয় লাঞ্চ সেবা",
    "ঢাকায় লাঞ্চ বক্স সেবার ডেলিভারি সময়",
    "ঢাকায় লাঞ্চ বক্স সেবার খাবারের মান নিয়ে গ্রাহক প্রতিক্রিয়া",
    "ঢাকায় মাসিক সাবস্ক্রিপশন বনাম প্রতি-খাবার পেমেন্ট পদ্ধতির জনপ্রিয়তা"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "আপনি মাসিক সাবস্ক্রিপশন পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করতে কেন আগ্রহী বা অনাগ্রহী?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h2",
      "text": "প্রতি-খাবার পেমেন্ট পদ্ধতিতে লাঞ্চ বক্স সেবা গ্রহণ করতে আপনার আগ্রহ বা অনাগ্রহের কারণ কী?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G4 · Cloud-kitchen lunch box

Should our Dhaka cloud-kitchen lunch box launch as a monthly subscription or as pay-per-meal?

Lunch delivery for office workers in Gulshan and Motijheel. Home-style rice meals, delivered by 1 pm.

- A: monthly subscription · 22 lunches a month for 3,500 taka, paid in advance.
- B: pay per meal · 150 taka per meal, order by 10 am the same day.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Office workers prefer the convenience of a monthly subscription over pay-per-meal."
    },
    {
      "id": "h2",
      "text": "The price of the monthly subscription is perceived as more cost-effective than pay-per-meal."
    },
    {
      "id": "h3",
      "text": "Flexibility in ordering (pay-per-meal) is more appealing to office workers than a fixed monthly plan."
    },
    {
      "id": "h4",
      "text": "Office workers are concerned about the quality and variety of meals in a subscription model."
    },
    {
      "id": "h5",
      "text": "Timely delivery by 1 pm is a critical factor in choosing a lunch service."
    },
    {
      "id": "h6",
      "text": "Office workers in Gulshan and Motijheel have different preferences for lunch delivery models."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Dhaka, Bangladesh",
      "age_min": 22,
      "age_max": 45,
      "occupation_keywords": [
        "office worker",
        "professional",
        "employee"
      ]
    },
    "query_text": "Office workers aged 22-45 in Dhaka, interested in lunch delivery services."
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How convenient do you find this lunch delivery offer? (1 = Not convenient at all, 5 = Extremely convenient)",
      "kind": "LIKERT5",
      "paraphrase": "Rate the convenience of this lunch delivery service. (1 = Very inconvenient, 5 = Very convenient)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "How cost-effective do you find this lunch delivery offer? (1 = Not cost-effective at all, 5 = Extremely cost-effective)",
      "kind": "LIKERT5",
      "paraphrase": "Evaluate the cost-effectiveness of this lunch delivery service. (1 = Very expensive, 5 = Very affordable)"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "Which aspect of this lunch delivery offer is more appealing to you?",
      "kind": "CHOICE",
      "options": [
        "Flexibility in ordering",
        "Fixed monthly plan",
        "None of these"
      ],
      "paraphrase": "What do you find more attractive about this lunch delivery service?"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "How concerned are you about the quality and variety of meals in this offer? (1 = Not concerned at all, 5 = Extremely concerned)",
      "kind": "LIKERT5",
      "paraphrase": "Rate your concern about the meal quality and variety in this service. (1 = No concern, 5 = High concern)"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "How important is timely delivery by 1 pm for you when choosing a lunch service? (1 = Not important at all, 5 = Extremely important)",
      "kind": "LIKERT5",
      "paraphrase": "Assess the importance of receiving your lunch by 1 pm. (1 = Not important, 5 = Very important)"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "Do you think your preference for this lunch delivery model would differ if you worked in a different area?",
      "kind": "CHOICE",
      "options": [
        "Yes, it would differ",
        "No, it would not differ",
        "Not sure"
      ],
      "paraphrase": "Would your choice of this lunch delivery service change if your workplace was in another location?"
    }
  ],
  "evidence_queries": [
    "Dhaka lunch delivery subscription prices",
    "Pay-per-meal lunch delivery services in Dhaka",
    "Customer reviews of lunch delivery services in Gulshan",
    "Office worker lunch preferences in Motijheel",
    "Timeliness of lunch delivery services in Dhaka",
    "Meal quality and variety in Dhaka cloud kitchens"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "What specific aspects of a monthly subscription do you find convenient or inconvenient?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h4",
      "text": "What are your specific concerns about the quality and variety of meals in a subscription model?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G5 · Employee pulse-survey SaaS

Should our employee pulse-survey tool for small businesses be anonymous by default or named by default?

A weekly five-question survey that small business owners send to their staff. Employees can vote on workplace ideas.

- A: anonymous by default · Owners see only team averages; no names.
- B: named by default · Owners see each answer with the employee's name, to follow up quickly.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Employees are more likely to provide honest feedback if the survey is anonymous by default."
    },
    {
      "id": "h2",
      "text": "Small business owners prefer named responses to address issues quickly."
    },
    {
      "id": "h3",
      "text": "Anonymity in surveys increases participation rates among employees."
    },
    {
      "id": "h4",
      "text": "Named responses help in identifying and rewarding proactive employees."
    },
    {
      "id": "h5",
      "text": "Employees feel more secure and valued when their feedback is anonymous."
    },
    {
      "id": "h6",
      "text": "Small business owners are concerned about the lack of accountability in anonymous surveys."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Bangladesh",
      "age_min": 25,
      "age_max": 55,
      "occupation_keywords": [
        "small business owner",
        "manager",
        "employee"
      ]
    },
    "query_text": "Small business owners, managers, and employees in Bangladesh, aged 25-55."
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How likely are you to provide honest feedback if the survey is anonymous by default? (1: Very unlikely, 5: Very likely)",
      "kind": "LIKERT5",
      "paraphrase": "To what extent would you provide honest feedback if the survey were anonymous by default? (1: Not at all likely, 5: Extremely likely)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "Which type of response do you prefer for addressing issues quickly?",
      "kind": "CHOICE",
      "options": [
        "Anonymous responses",
        "Named responses",
        "No preference",
        "None of these"
      ],
      "paraphrase": "What kind of response do you find more effective for quick issue resolution?"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "How does anonymity affect your willingness to participate in surveys? (1: Decreases willingness, 5: Increases willingness)",
      "kind": "LIKERT5",
      "paraphrase": "To what degree does anonymity influence your likelihood to participate in surveys? (1: Significantly decreases, 5: Significantly increases)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "Do you think named responses help in identifying and rewarding proactive employees?",
      "kind": "CHOICE",
      "options": [
        "Yes",
        "No",
        "Not sure",
        "None of these"
      ],
      "paraphrase": "In your opinion, do named responses assist in recognizing and rewarding proactive employees?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "How secure and valued do you feel when your feedback is anonymous? (1: Not secure or valued, 5: Very secure and valued)",
      "kind": "LIKERT5",
      "paraphrase": "To what extent do you feel secure and valued when your feedback is anonymous? (1: Not at all, 5: Very much)"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "Are you concerned about the lack of accountability in anonymous surveys?",
      "kind": "CHOICE",
      "options": [
        "Yes",
        "No",
        "Not sure",
        "None of these"
      ],
      "paraphrase": "Do you have concerns regarding accountability in anonymous surveys?"
    }
  ],
  "evidence_queries": [
    "Employee feedback honesty in anonymous surveys",
    "Small business owner preferences for named vs anonymous surveys",
    "Participation rates in anonymous vs named surveys",
    "Benefits of named responses in employee surveys",
    "Employee feelings of security in anonymous feedback",
    "Concerns about accountability in anonymous surveys"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "Why do you think anonymity affects the honesty of feedback?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h2",
      "text": "Can you explain why you prefer named responses for addressing issues?"
    },
    {
      "id": "p3",
      "hypothesis_id": "h6",
      "text": "What specific accountability concerns do you have with anonymous surveys?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G6 · Invoicing SaaS trial

Should our invoicing software for small shops use a freemium plan or a 14-day free trial?

Simple invoicing and bKash payment links for small retailers and wholesalers.

- A: freemium · Free forever for up to 20 invoices a month; 500 taka per month for more.
- B: 14-day trial · All features free for 14 days, then 400 taka per month.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Customers prefer a freemium model over a 14-day trial for initial engagement."
    },
    {
      "id": "h2",
      "text": "The 14-day trial model leads to higher conversion rates to paid plans than the freemium model."
    },
    {
      "id": "h3",
      "text": "Price sensitivity affects the choice between freemium and 14-day trial models."
    },
    {
      "id": "h4",
      "text": "Customers value the ability to send more invoices per month over having all features available for a limited time."
    },
    {
      "id": "h5",
      "text": "Ease of use and integration with bKash is a significant factor in choosing an invoicing service."
    },
    {
      "id": "h6",
      "text": "Small retailers and wholesalers are more likely to continue using the service if they see immediate value during the trial period."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Bangladesh",
      "age_min": 22,
      "age_max": 60,
      "occupation_keywords": [
        "retailer",
        "wholesaler",
        "small business owner"
      ]
    },
    "query_text": "Small business owners in Bangladesh, aged 22-60, using invoicing and payment solutions."
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How likely are you to choose a service that offers a free plan with limited features over a time-limited free trial? (1: Very unlikely, 5: Very likely)",
      "kind": "LIKERT5",
      "paraphrase": "What is the likelihood that you would select a service with a permanent free plan with restrictions instead of a temporary free trial?"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "Which model do you think would lead you to subscribe to a paid plan more quickly?",
      "kind": "CHOICE",
      "options": [
        "Freemium model",
        "14-day trial model",
        "Neither",
        "Both equally"
      ],
      "paraphrase": "Which option do you believe would prompt you to upgrade to a paid plan sooner?"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "How important is the monthly cost when deciding between these two service models? (1: Not important at all, 5: Extremely important)",
      "kind": "LIKERT5",
      "paraphrase": "To what extent does the monthly fee influence your decision between the two service options?"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "Would you prefer a service that allows more invoices per month or one that offers all features for a limited time?",
      "kind": "CHOICE",
      "options": [
        "More invoices per month",
        "All features for a limited time",
        "Neither",
        "Both equally"
      ],
      "paraphrase": "Do you favor a service with a higher invoice limit or one with full features for a short period?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "How crucial is the integration with bKash in your decision to use an invoicing service? (1: Not crucial at all, 5: Extremely crucial)",
      "kind": "LIKERT5",
      "paraphrase": "How significant is bKash integration in your choice of an invoicing service?"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "What factors would make you continue using an invoicing service after the trial period?",
      "kind": "OPEN",
      "paraphrase": "What reasons would lead you to keep using an invoicing service once the trial ends?"
    }
  ],
  "evidence_queries": [
    "Freemium vs trial conversion rates for SaaS in Bangladesh",
    "Price sensitivity of small business owners in Bangladesh",
    "bKash integration importance for small businesses",
    "Invoicing needs of small retailers and wholesalers in Bangladesh",
    "Adoption rates of SaaS models in Bangladesh",
    "Customer retention strategies for SaaS in Bangladesh",
    "Comparison of freemium and trial models in SaaS",
    "Impact of invoice limits on SaaS adoption in Bangladesh"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "What specific features in a freemium model would make it more appealing to you?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h2",
      "text": "Can you describe a scenario where a 14-day trial led you to purchase a service?"
    },
    {
      "id": "p3",
      "hypothesis_id": "h6",
      "text": "What immediate value do you expect to see during a trial period that would convince you to continue using the service?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G7 · Savings app model

Should our savings app focus on automatic round-ups or on goal-based saving plans?

A mobile savings app linked to mobile financial services. We do not offer loans and make no credit decisions.

- A: round-ups · Every payment is rounded up to the next 10 taka and the change is saved.
- B: goal-based · Users set a goal such as Eid shopping and save a fixed amount each week.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Users prefer automatic round-ups for their convenience."
    },
    {
      "id": "h2",
      "text": "Users find goal-based saving plans more motivating."
    },
    {
      "id": "h3",
      "text": "Users are more likely to save consistently with automatic round-ups."
    },
    {
      "id": "h4",
      "text": "Goal-based saving plans lead to higher overall savings."
    },
    {
      "id": "h5",
      "text": "Users perceive automatic round-ups as less intrusive to their spending habits."
    },
    {
      "id": "h6",
      "text": "Users feel a greater sense of achievement with goal-based saving plans."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Bangladesh",
      "age_min": 20,
      "age_max": 50,
      "occupation_keywords": [
        "salaried",
        "self-employed",
        "business owner"
      ]
    },
    "query_text": "Adults in Bangladesh aged 20-50 who use mobile financial services and are interested in saving money."
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How convenient do you find this savings method? (1: Not convenient at all, 5: Extremely convenient)",
      "kind": "LIKERT5",
      "paraphrase": "Rate the convenience of this savings method. (1: Very inconvenient, 5: Very convenient)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "How motivating do you find this savings method? (1: Not motivating at all, 5: Extremely motivating)",
      "kind": "LIKERT5",
      "paraphrase": "Rate the motivational aspect of this savings method. (1: Not at all motivating, 5: Very motivating)"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "How likely are you to save consistently with this method? (1: Not likely at all, 5: Extremely likely)",
      "kind": "LIKERT5",
      "paraphrase": "Rate your likelihood of saving consistently using this method. (1: Very unlikely, 5: Very likely)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "Which savings method do you think will lead to higher overall savings?",
      "kind": "CHOICE",
      "options": [
        "Automatic round-ups",
        "Goal-based saving plans",
        "Neither",
        "Both equally"
      ],
      "paraphrase": "Which method do you believe results in greater total savings?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "How intrusive do you find this savings method to your spending habits? (1: Not intrusive at all, 5: Extremely intrusive)",
      "kind": "LIKERT5",
      "paraphrase": "Rate the intrusiveness of this savings method on your spending habits. (1: Not at all intrusive, 5: Very intrusive)"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "How much of a sense of achievement do you feel with this savings method? (1: No sense of achievement, 5: A great sense of achievement)",
      "kind": "LIKERT5",
      "paraphrase": "Rate the sense of achievement you feel with this savings method. (1: No achievement, 5: High achievement)"
    }
  ],
  "evidence_queries": [
    "Automatic round-up savings app adoption rates in Bangladesh",
    "Goal-based savings app adoption rates in Bangladesh",
    "User reviews of automatic round-up savings apps in Bangladesh",
    "User reviews of goal-based savings apps in Bangladesh",
    "Comparison of savings amounts between automatic round-up and goal-based methods",
    "Consumer preferences for savings methods in Bangladesh",
    "Impact of automatic round-up savings on spending habits",
    "Impact of goal-based savings on user motivation in Bangladesh"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "What specific features make automatic round-ups convenient for you?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h2",
      "text": "What aspects of goal-based saving plans do you find motivating?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G8-bn · অনলাইন টিউশনের দাম

আমাদের অনলাইন গণিত টিউশন কি গ্রুপ ক্লাস হিসেবে বিক্রি করব, নাকি একজন-একজন সেশন হিসেবে?

ঢাকার মাধ্যমিক স্কুলের শিক্ষার্থীদের জন্য অনলাইন টিউশন। ক্রেতা এবং জরিপের উত্তরদাতা তাদের অভিভাবকেরা।

- ক: গ্রুপ ক্লাস · প্রতি ক্লাসে সর্বোচ্চ ১০ জন, মাসে ২,০০০ টাকা।
- খ: একজন-একজন · ব্যক্তিগত সেশন, মাসে ৬,০০০ টাকা।

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "অভিভাবকরা গ্রুপ ক্লাসের তুলনায় ব্যক্তিগত সেশনের জন্য বেশি মূল্য দিতে ইচ্ছুক।"
    },
    {
      "id": "h2",
      "text": "অভিভাবকরা মনে করেন যে ব্যক্তিগত সেশন শিক্ষার্থীদের জন্য বেশি কার্যকর।"
    },
    {
      "id": "h3",
      "text": "অভিভাবকরা গ্রুপ ক্লাসের সামাজিক মিথস্ক্রিয়া উপকারী মনে করেন।"
    },
    {
      "id": "h4",
      "text": "অভিভাবকরা মাসিক খরচের ভিত্তিতে টিউশন সেবা বেছে নেন।"
    },
    {
      "id": "h5",
      "text": "অভিভাবকরা শিক্ষার্থীদের সময়সূচির নমনীয়তা মূল্যায়ন করেন।"
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Dhaka, Bangladesh",
      "age_min": 30,
      "age_max": 55,
      "occupation_keywords": [
        "parent",
        "guardian"
      ]
    },
    "query_text": "ঢাকার মাধ্যমিক স্কুলের শিক্ষার্থীদের অভিভাবক"
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "আপনি কি মনে করেন যে ব্যক্তিগত সেশনের জন্য অতিরিক্ত মূল্য প্রদান করা যুক্তিযুক্ত? (১ = একেবারেই না, ৫ = সম্পূর্ণভাবে)",
      "kind": "LIKERT5",
      "paraphrase": "ব্যক্তিগত সেশনের জন্য অতিরিক্ত মূল্য প্রদান করা কি আপনার কাছে যুক্তিযুক্ত মনে হয়? (১ = একেবারেই না, ৫ = সম্পূর্ণভাবে)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "আপনার মতে কোন সেশন শিক্ষার্থীদের জন্য বেশি কার্যকর?",
      "kind": "CHOICE",
      "options": [
        "গ্রুপ ক্লাস",
        "ব্যক্তিগত সেশন",
        "দুটোই সমান",
        "কোনোটাই না"
      ],
      "paraphrase": "শিক্ষার্থীদের জন্য কোন সেশন বেশি কার্যকর বলে আপনি মনে করেন?"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "গ্রুপ ক্লাসের সামাজিক মিথস্ক্রিয়া কি শিক্ষার্থীদের জন্য উপকারী বলে আপনি মনে করেন? (১ = একেবারেই না, ৫ = সম্পূর্ণভাবে)",
      "kind": "LIKERT5",
      "paraphrase": "শিক্ষার্থীদের জন্য গ্রুপ ক্লাসের সামাজিক মিথস্ক্রিয়া কি উপকারী বলে আপনি মনে করেন? (১ = একেবারেই না, ৫ = সম্পূর্ণভাবে)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "আপনি কি মাসিক খরচের ভিত্তিতে টিউশন সেবা বেছে নেন?",
      "kind": "CHOICE",
      "options": [
        "হ্যাঁ",
        "না",
        "কখনো কখনো",
        "নির্ভর করে",
        "উল্লেখযোগ্য নয়"
      ],
      "paraphrase": "আপনি কি মাসিক খরচের উপর ভিত্তি করে টিউশন সেবা বেছে নেন?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "আপনার জন্য শিক্ষার্থীদের সময়সূচির নমনীয়তা কতটা গুরুত্বপূর্ণ? (১ = একেবারেই না, ৫ = অত্যন্ত গুরুত্বপূর্ণ)",
      "kind": "LIKERT5",
      "paraphrase": "শিক্ষার্থীদের সময়সূচির নমনীয়তা আপনার জন্য কতটা গুরুত্বপূর্ণ? (১ = একেবারেই না, ৫ = অত্যন্ত গুরুত্বপূর্ণ)"
    }
  ],
  "evidence_queries": [
    "ঢাকায় অনলাইন টিউশনের গড় মূল্য",
    "ব্যক্তিগত সেশন বনাম গ্রুপ ক্লাসের কার্যকারিতা",
    "ঢাকায় অভিভাবকদের টিউশন পছন্দ",
    "অনলাইন টিউশনের সামাজিক মিথস্ক্রিয়া",
    "ঢাকায় শিক্ষার্থীদের সময়সূচির নমনীয়তা"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h1",
      "text": "আপনি কেন মনে করেন যে ব্যক্তিগত সেশনের জন্য অতিরিক্ত মূল্য প্রদান করা যুক্তিযুক্ত?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h2",
      "text": "আপনার মতে ব্যক্তিগত সেশন কেন শিক্ষার্থীদের জন্য বেশি কার্যকর?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```

## G8 · Online tutoring pricing

Should our online maths tutoring be sold as group classes or as one-to-one sessions?

Online tutoring for secondary school students in Dhaka. The buyers and survey respondents are their parents.

- A: group classes · Up to 10 students per class, 2,000 taka per month.
- B: one-to-one · Private sessions, 6,000 taka per month.

| Hypotheses | Questions | Neutrality | Evidence queries | Estimate | Total |
|---|---|---|---|---|---|
| ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 2 | ___ / 10 |

Findings and deductions: ____________________________________________

```json
{
  "hypotheses": [
    {
      "id": "h1",
      "text": "Parents prefer group classes due to lower cost."
    },
    {
      "id": "h2",
      "text": "Parents believe one-to-one sessions offer better educational outcomes."
    },
    {
      "id": "h3",
      "text": "Parents are concerned about the social interaction opportunities in group classes."
    },
    {
      "id": "h4",
      "text": "Parents are willing to pay more for personalized attention in one-to-one sessions."
    },
    {
      "id": "h5",
      "text": "Parents consider the price difference between group and one-to-one sessions significant."
    },
    {
      "id": "h6",
      "text": "Parents prioritize educational quality over cost when choosing tutoring options."
    }
  ],
  "panel_spec": {
    "size": 24,
    "min_personas": 12,
    "facets": {
      "region": "Dhaka, Bangladesh",
      "age_min": 30,
      "age_max": 55,
      "occupation_keywords": [
        "parent",
        "guardian",
        "education"
      ]
    },
    "query_text": "Parents of secondary school students in Dhaka interested in online tutoring."
  },
  "questions": [
    {
      "id": "q1",
      "hypothesis_id": "h1",
      "text": "How important is the cost of this service in your decision to choose it? (1: Not important at all, 5: Extremely important)",
      "kind": "LIKERT5",
      "paraphrase": "To what extent does the cost influence your decision to select this service? (1: Not at all, 5: Very much)"
    },
    {
      "id": "q2",
      "hypothesis_id": "h2",
      "text": "How effective do you believe this service is in improving your child's educational outcomes? (1: Not effective at all, 5: Extremely effective)",
      "kind": "LIKERT5",
      "paraphrase": "How much do you think this service will enhance your child's learning results? (1: Not at all, 5: Very much)"
    },
    {
      "id": "q3",
      "hypothesis_id": "h3",
      "text": "How concerned are you about your child missing social interaction opportunities with this service? (1: Not concerned at all, 5: Extremely concerned)",
      "kind": "LIKERT5",
      "paraphrase": "To what degree are you worried about the lack of social interaction for your child with this service? (1: Not at all, 5: Very much)"
    },
    {
      "id": "q4",
      "hypothesis_id": "h4",
      "text": "Would you be willing to pay more for personalized attention in this service?",
      "kind": "CHOICE",
      "options": [
        "Yes",
        "No",
        "Maybe",
        "None of these"
      ],
      "paraphrase": "Are you open to spending extra for individualized attention in this service?"
    },
    {
      "id": "q5",
      "hypothesis_id": "h5",
      "text": "Do you find the price difference between the two services significant?",
      "kind": "CHOICE",
      "options": [
        "Yes",
        "No",
        "Not sure",
        "None of these"
      ],
      "paraphrase": "Is the cost gap between the two services noticeable to you?"
    },
    {
      "id": "q6",
      "hypothesis_id": "h6",
      "text": "When choosing a tutoring service, which factor is more important to you?",
      "kind": "CHOICE",
      "options": [
        "Cost",
        "Educational quality",
        "Both equally",
        "None of these"
      ],
      "paraphrase": "What is more crucial for you when selecting a tutoring service?"
    }
  ],
  "evidence_queries": [
    "Dhaka online tutoring group class prices",
    "Dhaka online tutoring one-to-one session prices",
    "Parental preferences for group vs one-to-one tutoring in Dhaka",
    "Educational outcomes of group vs one-to-one tutoring",
    "Social interaction benefits in group tutoring",
    "Parental willingness to pay for personalized education in Dhaka"
  ],
  "probes": [
    {
      "id": "p1",
      "hypothesis_id": "h2",
      "text": "What specific educational outcomes do you expect from one-to-one sessions?"
    },
    {
      "id": "p2",
      "hypothesis_id": "h3",
      "text": "Can you elaborate on your concerns about social interaction in group classes?"
    },
    {
      "id": "p3",
      "hypothesis_id": "h4",
      "text": "What aspects of personalized attention do you value most in one-to-one sessions?"
    }
  ],
  "sensitivity": {
    "enabled": true,
    "variants": [
      "PARAPHRASE",
      "REORDER"
    ]
  },
  "estimate": {
    "calls": 151,
    "tokens": 377500
  }
}
```
