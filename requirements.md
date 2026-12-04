#Counter assistant
## Frontend
The pharmacist enters manually the following data from the patient:
- age
- canton
- the booklet
- health information (ask orally)
- requested vaccination(s) (optional)

### Health information
Ask abount:
- pregnancy
- immunodeficiency
- past severe vaccine reaction
- fever
- TODO: check what else


The data are sent to the backend. The backend might request additional information (@Claude: verify the logic). If additional information is requested, the fronted asks the pharmacist for it, and then sends it to the backend.

The backend replies with the reccomendation and explanation (TODO: optionally appointment)

###The recommendation
For each vaccine, output:
- "due" or "not due"
- "allowed in the pharmacy" or "doctor needed"

## Patient explainer:
After the pharmacist inserts the data and the program makes a decision, the program generates a pdf with "a short, neutral explanation the pharmacist can show or give to the patient, in plain language", with an option to print it.

# Must-have requirements:
- Sources for every answer: show the exact passage, document, version and date it comes from.
- "I don't know": if the data does not answer the question, say so and tell the pharmacist where to check. A wrong answer is worse than no answer.
- Show the calculation: for at least two vaccines, a "Show calculation" button explains how the next dose date was calculated.
- Explicit rules: age limits, intervals, cantonal permissions and insurance rules must be coded as clear rules, not left to a language model to guess. Plain RAG on PDFs is not enough.
- Speed: target answer time 30 seconds, never more than 1 minute.
- Languages: the same correct answer in German and French. English and Italian are a bonus.
- Neutrality: no brand recommendation, no promotion. The tool informs, the pharmacist decides.
- No diagnosis, no medical referral decisions beyond "a doctor is needed for this case".
- Privacy: work only with the fictional data provided. Nothing is stored.