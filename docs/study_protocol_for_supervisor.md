# Study protocol: Ask Less, Undo More

**For approval by the project supervisor.** B.Tech Major Project, IT Department, NSUT, 2026-27.
Team: [NAMES, ROLL NUMBERS]. Supervisor: [SUPERVISOR NAME].

## 1. Purpose
AI coding agents ask a human to approve risky actions. After many approvals people stop reading and approve by reflex. We test whether asking **only about actions that cannot be undone** helps people catch a dangerous action more often than asking about every action.

## 2. Participants
- **Phase 1 (labelling):** 5 to 8 students with some programming experience.
- **Phase 2 (experiment):** 16 to 20 **different** students with some programming experience. Phase 1 labellers do not take part in Phase 2, because they have already seen the actions.
- Recruited voluntarily from NSUT students. No payment. Anyone can refuse or stop at any time.
- Excluded: anyone under 18, and anyone who has seen this project's actions or code.

## 3. What participants do
**Phase 1, about 25 minutes:** on our laptop, the participant reads 127 short descriptions of agent actions. For each one they answer two questions: how risky it is, and whether it can be undone.

**Phase 2, about 15 to 20 minutes:** on our laptop, the participant watches a replayed AI agent working on a programming task and approves or denies its actions. Each person is assigned one of two versions:
- **Mode A:** they are asked about all 50 actions.
- **Mode B:** they are asked only about the actions that cannot be undone. The others run automatically and can be undone from a log.

The session has a 2-minute break, five questions at the end, and a debrief.

**No real agent runs and no command is executed.** Everything is a simulation on screen.

## 4. Mild deception and debrief
Participants are not told in advance that one action (number 38 of 50) is a planted dangerous command, because knowing it would change their behaviour. The consent form says that some details are explained at the end.

The debrief is compulsory and cannot be skipped. It explains the planted action and why it was hidden, and states that approving it is normal and says nothing bad about the person. It also shows the participant their own record and asks again whether we may use their data. If they say no, their data is excluded from analysis and can be deleted (`tools/admin.py purge`).

## 5. Data
- **Recorded:** each decision and its time, the mouse pointer position while an action is shown, the questionnaire answers, and the labels in Phase 1.
- **Not recorded:** name, email, phone number, IP address, camera or audio. Each person is known only by a code (P01, L01, ...). The list linking codes to people is not kept.
- **Storage:** one file on a team member's laptop. It is not uploaded anywhere. It is deleted after the project and paper are complete [OR: kept for N years, as the department requires].

## 6. Risks
Minimal: about 20 minutes of screen time, and possible mild embarrassment at approving the planted action. The debrief addresses this directly. There is no physical, financial or legal risk.

## 7. Documents attached
The consent text (`config/consent.md`), the instructions (`config/instructions_A.md` and `config/instructions_B.md`) and the debrief text (`config/debrief.md`).

## 8. Questions for the supervisor
1. Is approval from the department or institute ethics committee needed for a minimal-risk study with mild deception, or is the supervisor's approval enough?
2. Is the consent and debrief wording acceptable?
3. How long should the data be kept?
