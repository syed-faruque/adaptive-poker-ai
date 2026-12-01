# Adaptive Poker AI

A heads-up Texas Hold’em game in Streamlit. Play against an opponent that scouts your betting, compares moves in expected chips, then learns when you are likely to fold. Each browser session has its own game and model.

## Play

On Windows, double-click **Play Poker.cmd**. It uses the project’s virtual environment and opens the game in your browser. On a fresh copy it creates that environment and installs the dependencies. Keep the launcher window open while playing. Close it or press Ctrl+C to stop the server.

For manual setup, use Python 3.11 or newer with Streamlit and a compatible CPU PyTorch build. Run these commands from this folder on Windows.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1
```

On macOS or Linux, create the environment with `python3 -m venv .venv` and use `.venv/bin/python` for the last two commands. Open the local URL printed by Streamlit. Refreshing the browser starts a fresh session.

**Demo hands** opens three untimed river checkpoints.

- **Before the bluffs** and **Frequent bluffer** put you on the same missed straight draw. The first loads 12 simulated hands and the second loads 64 from the same session. Choose **Bet 20 chips** to see how the AI responds to the same bluff at each point.
- **Frequent folder** loads 56 hands against a different simulated player. You hold a pair of kings. **Check** to give the AI the option to bet, then **Call 4** to see its cards or **Fold** to give it the pot. The review shows the recorded river folds, the PyTorch model’s prediction, and what the bet would have been worth at the earlier scouting estimate.

Each checkpoint uses the regular betting controls and solver. In the hand review, choose **Deal next hand** to continue with the same AI and its betting history. If either player runs out of chips, **Rebuy and deal next hand** refills both stacks to 200. **Replay hand** restores the checkpoint. **Return to my game** brings back your original table and turn clock in the same browser session. Bookmark the demo URL to reopen the starting position.

Use **Call**, **Raise** or **Bet**, **Check**, and **Fold** when they light up. Open **Bet** or **Raise** to type a whole-chip amount, use the slider or +/− controls, or pick **Min**, **1/2 pot**, **3/4 pot**, **Pot**, or **All in**. The amount is your total wager on this street, with its big-blind equivalent alongside it. Confirm to play the wager or choose **Back** to return to the hand.

The banner on the felt shows the AI’s actual move, amount, and street. When it calls before the flop and acts again on the flop, the banner shows both moves. **Log / Ledger** lets you review the current hand, earlier AI decisions, and your net chip gain or loss across completed hands.

An **AI hand review** opens when a hand ends. It reveals the AI’s two cards and starts with its last decision. Use **Previous**, **Next**, or the decision list to step through the hand. Each move shows the board and pot at that moment, its showdown estimates, and the reason it chose that action. In risk/reward and adaptive mode you can compare the expected chips for each move and the equity needed to call. **How the AI read your bets** shows how your wagers changed its estimate. **Bet sizes and earlier hands** shows which observations it used. The fold prediction explains how often it expected you to fold to its own wager. To revisit a completed hand, open **Log / Ledger → Ledger**, expand the hand, and choose **Review AI decisions**.

The keyboard shortcuts are **C** for call, **R** to size a bet or raise, **K** for check, **F** for fold, **L** for the log, and **Esc** to go back. Each turn has a 60-second clock. **Extra time** (**T**) adds 30 seconds once per turn. When time expires, you check if possible and otherwise fold. Automatic actions do not train the opponent. **Stop game** asks for confirmation before ending the current game.

## Table rules

- Each player buys in for 200 play chips. Blinds are 1 and 2. The dealer posts the small blind, acts first preflop, and acts last on subsequent streets. The button alternates.
- You can open for at least the big blind and raise by at least the last full bet or raise increment. The smaller stack caps every wager. When that stack cannot make a full raise, its all-in total is still available. A pot-sized raise includes the chips needed to call before calculating the raise. The AI compares one representative aggressive size per decision. Its usual increment is 2 preflop and on the flop and 4 on the turn and river, adjusted to the legal minimum and effective stack.
- Calling the small blind up to the big blind leaves the big blind an option to check or raise. A fold awards the pot immediately. Matched all-ins run out the board automatically. At showdown, the best five of seven cards win and identical ranks split the pot.
- Stacks carry between hands. If a player goes broke, **Rebuy and deal next hand** starts both players at 200 again and retains the opponent model. The AI’s hole cards stay face down during betting and turn face up at the end of every hand, including folds.

## AI modes

| Mode | When it runs | How it chooses |
| --- | --- | --- |
| Probability | Hands 1–12 | Bet or raise at 65% showdown win probability. Otherwise check if possible, call at 40% or higher, and fold below 40% when facing a wager. |
| Risk/reward | From hand 13, for at least one hand | Maximize expected net chips using your current betting line and tendencies frozen after scouting. Opening bets and raises have separate human fold rates. With fewer than four scouting replies of that kind, the fold rate defaults to 35%. |
| Adaptive | From the next hand after 16 responses to AI raises and at least one risk/reward hand | Update the estimate of your possible cards from recent betting and showdowns. Use the same chip calculation with situation-specific fold probabilities from a PyTorch logistic model. |

In ordinary play, your voluntary replies train the fold model. Every voluntary AI bet or raise saves the public features available **before** the human acts. A fold is a positive label. A call or reraise is a negative label. Opening bets supply additional training examples. Only replies to true raises count toward the 16-response transition.

The four features are the street, the amount the opponent must call relative to the current pot, the opponent’s prior fold rate against that type of wager, and whether the wager is a raise. Empirical rates use a four-observation prior with a 35% fold mean. The regularized logistic model refits on the most recent 256 labeled wagers when a new observation is available for an adaptive decision.

## Search and hidden information

The dealer owns the actual hands and shuffled deck. The solver receives an immutable view containing its own two cards, the board, positions, betting state, legal moves, and public history. It uses a separate random generator. Each trial draws an opponent hand and missing community cards together, without replacement, from the unseen cards. The default budget is 1,000 deals. On the river that budget covers all 990 possible opponent hands, so the solver evaluates each exactly once.

Probability mode treats each possible opposing hand equally. In the two expected-chip modes, each voluntary bet or raise can change the weight of those hands. The AI measures opening bets against the pot before the bet. For a raise, it measures the raise increment against the pot after calling. It uses the largest relative wager on each street and gives earlier streets less weight when combining the evidence.

The range estimate starts with the assumption that large, infrequent bets more often come from strong hands. It tracks how often you could make a comparable wager and how often you did. Sizes are grouped below half pot, from half pot to under pot, from pot to under twice pot, and at least twice pot. It compares opening bets and raises separately on each street. At a genuine showdown it also learns which strength tier your earlier wagers came from. Ranking uses card ranks, pairs, suitedness and connectivity preflop, then made-hand strength on the board available at each wager. A weak made hand on the flop can still have a draw. The starting estimates and three strength tiers are heuristics.

Frequent large bets widen the estimate. Showing weak cards after similar wagers gives weak hands more weight in future decisions. Risk/reward uses the scouting snapshot, and adaptive uses the most recent 256 voluntary betting opportunities from completed hands. A fold supplies public betting history only. The hand review saves the estimate used at the time of the move.

The depth-limited expectimax tree has a maximizing AI root, a fold/call opponent chance node after a bet or raise, and a card-outcome chance node at showdown. A check, call, or called wager reaches the showdown evaluation with subsequent streets checked down. Actual play offers all legal responses, including reraises. Each action at a decision uses the same sampled outcomes.

Values measure expected stack change from the current decision. If the current pot is `P`, the AI’s additional payment is `C`, an opponent call would add `O`, the fold probability is `f`, and showdown equity is `e = Pr(win) + 0.5 × Pr(tie)`, the values are

| Action | Expected net chips |
| --- | --- |
| Fold | `0` |
| Check | `e × P` |
| Call | `e × (P + C) − C` |
| Bet or raise | `f × P + (1 − f) × [e × (P + C + O) − C]` |

Calling breaks even when `e = C / (P + C)`. A bet of 20 into 20 leaves 40 in the pot before the AI acts. Calling costs 20 and produces a final pot of 60, so the AI needs one-third equity to break even.

## Verification

From this folder on Windows, run the regression suite with the same environment used to play.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests exercise betting order, short stacks, kickers and split pots, hidden information, joint sampling, expected chip values, mode transitions, PyTorch learning, and Streamlit controls.
