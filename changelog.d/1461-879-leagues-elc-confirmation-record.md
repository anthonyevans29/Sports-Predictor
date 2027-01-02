## 2027-01-02 (#1461: 879-leagues-elc-confirmation-record — leagues-elc-v1's confirmation is recorded: NOT CONFIRMED, the entry closed (addenda 877 item 3, 878 items 1 to 4, 879 item 3))
- **docs/registry:** the laptop's record branch merged byte-identical at d3a1a2d3: the entry's confirmation and status, its 60 scored ids and its reservation. Mean log-loss 1.162814 against the close's 1.115752 on the same 60 games, above by 0.047063.
- **What follows from the record, with no code change:** the entry reads closed, and the Championship's fence is lifted (448 item 1(b); 878 item 3(c)). ELC stays market-only on the Desk. The close's own record scores ELC's games from 2026-12-06 on, where it had counted them as fenced (687 item 2(b)).
- **Tests:** three pins in tests/test_leagues_declaration_220.py and tests/test_leagues_window.py move from confirming to the recorded state.
- No model, gate, bar, export, timer or roadmap date changes.
