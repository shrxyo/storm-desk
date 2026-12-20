# Agent prompts

Prompts given to the coding agent (Claude Code), in order.

## 1. Kickoff (design)

> read these following files: 1. ASSIGNMENT.pdf 2. storm_reports.csv 3. Storm_Desk_Problem_Statement.docx
> Use superpowers brainstorming mode to understand the problem to discuss and lay out a plan before we start anything.

## 2. Design decisions

> a free api key is what i plan to use for this project

> First approach sounds good to me and the key is for Gemini Flash

> I want to confirm if a human in the loop is necessary for the extraction process to validate the correctness of the data.

> yes, add the review step to the design doc. And also would like to point out that theres a limit on how much I can write on my plan. other than that, everything seems good so far.

## 3. Plan

> for the PLAN.md file, theres no need to be keeping a track of time for every step. what i need is a clean plan laid out for execution. other than that point, everything seems good to me. Build it natively.

## 4. Build

## 5. Calibration rulings (after reviewing the first records)

> SD-003: I think closure cannot be assumed as phycial damage. It is mentioned in the report that the road is closed because of blowing snow and low visibility.
> SD0007: Leave it as high wind. Do not claim it as an event until explicitly mentioned.
> SD0009: Roads are temporarily closed because of the floods, so its not road damage until the said damage is explained in detail.
> I will add a groq api key as it has a higher daily limit.

## 6. Event-type rulings and log review

> 1. Option B 2. Sure. I think it should be a flash flood
>    I would also like to see the finished validation_log.jsonl before running it on the entire dataset. Because the model seems to miss a few important numbers from the report.

## 7. Damaged field shape

> each field should have value and quote pair. and if the report does not mention it, both should be marked null. but I see that you've left it as an empty list for many entires (eg: SD-0002, SD-0003, SD-0009, SD-0010). If no damage is mentioned, report it as null.

## 8. Groq quota

> wait for the daily reset and finish the reports tomorrow.

## 9. Page error

> there seems to be an error in the console for the webpage. Uncaught Error: Minified React error #62 ... please diagnose this.

## 10. Query rate limits

> Can you implement options 1 and 2? (Give questions their own Groq model, gpt-oss-20b, and cache each question's plan so repeats cost no request.)

## 11. Evaluation

> is there any validation or evaluation phase in our architecture?

> yes! (build the hand-checked record set and the example-question check)

## 12. Review decisions

> SD-0014: Thats a recorded death by drowning / SD-0026: hail_size_in should be 5.20 / SD-0040: deaths are two / SD-0056: cost should be a sum of all the expenses. 13.2+2.65 mil dollars / SD-0061: the damaged section sounds fair to me / SD-0066: injuries: 2 / SD-0072: deaths: 1 (caused vs contributed) / SD-0079: deaths: 1 (pronounced dead) / SD-0106: extraction looks good to me / SD-0119: looks good / SD-0145: yep, closure is not a damage. but the road was closed because of the fallen trees. which means that trees were damaged. / SD-0158: all good / SD-0165: deaths: 1, injuries: 1 / SD-0122: event_type should be rainfall, shouldnt it? / SD-0132, SD-0011: sounds good / everything else looks good to me

## 13. Heat deaths and the extraction model

> make contributing factor also into death count.

> also, werent you using a qwen model for extraction? just confirming

## 14. Finish extraction

> go with option 2 (keep the 152, extract the remaining 148 on gpt-oss-120b only)

## 15. Review list and project context

> can you explain why review.md still has the reports that i have already approved? please keep review.md clean to only currently flagged reports.

> Write a claude.md file to keep a track of all the context in this project. write up the updates of this project so far.

> is it possible to run the extraction on the remaining reports?

## 16. Model for questions

> also, I want to use a different api for query answering. since 120b model is already being used for extraction, which good models (possibly through groq, ollama or any open source) would you suggest?

## 17. Question model stays; corrections approved

> lets not move the questions to gemini flash and lets keep it to gpt-oss-20b. on point 2: yes, that should work. on point 1: I will review the md file later.
>
> give me an update on how many reports have been extracted so far.

## 18. Finish extraction

> work on the remaining extraction

> whats the update?

> change the query model from gemini flash to gpt oss 20b or 120b (if tokens are left)

> what is left to do now, before committing?

> yes, commit these changes to the build branch

## 19. A wrong answer

> ok, i did not get a correct answer for this prompt: "How many injuries happened due to tornadoes?" why?

> yes, commit them. Next, I will review the remaining reports on review.md.

> check this prompt: "how many deaths happened because of storms?" or "how many deaths happened because of tornadoes?" both dont work. whydo you think so? diagnose.

## 20. Review of the flagged reports

> review.md: SD-0052 looks good (schools closed because of power line damage, no damage to the school itself); SD-0086 if a tornado has several ratings should all be reported? (no change now, a mental note); SD-0112 the text says the avalanche was large enough NOT to kill anyone, no one died; SD-0229 event type can be "rainfall", no severity stated; SD-0241 event type none, it looks like an accident, death count and a precise summary are enough; SD-0247 event type none, no cause stated; SD-0265 unsure how to put a number on a string description; the rest look good.

## 21. Search bug

> Fix the search bug where "tornadoes" doesn't match "tornado".

> yes, commit this

## 22. Spot checks

> yes, pick 10 random reports to hand-check

> yeah property damage should be considered as none, but SD-0159 looks fine to me. But can you pick up 10 more random reports for spot check.

> the model interpreted "well-above average" heat as excessive heat. which sounds fair. so let it be as it is. property damage should be 5,000,000 and summary should include the "may have exceeded" part. check 10 more docs for spot check

> i think its better to include damage costs in wildfires since these costs come from: firefighting operations, public health impacts from smoke, disrupted infrastructure and local economies, and long-term watershed and environmental rehabilitation. SD-167 seems fine to me. SD-0156 also seems fine. SD-0280 could be both combination of heavy rainfall and flash flooding. including more than one tags for each field could a possible future work. but for now please label it to whatever seems fine.

> yes, commit these changes

## 23. README

> yes. (start on the README and run.sh: Groq setup, overrides, mixed-model note, known gaps, what I would do next)

> make the instructions to start it more clear pls

> I just checked the logs on groq dashboard. most of the extraction was done on the 120b model, but a portion of it was done on qwen/qwen3.8-27b. although its a small percentage. its worth mentioning that in the readme file.

> yes, commit these changes

## 24. Whole-branch review

> yes, start the whole-branch review

> yes, fix the five issues

> commit the changes
