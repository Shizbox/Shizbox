# HUNTER X 1.10.0 — Elite Market Engine Upgrade Brief

**Status:** design and implementation plan only. This file is not executable trading code and does not enable any new strategy.  
**Base:** HUNTER X 1.9.1 RPC-resilience candidate.  
**Primary goal:** improve repeatable, independently measured net PCOCK/WPLS returns on PulseChain without increasing aggregate capital exposure beyond the user's 90% ceiling.

## 1. Current system — verified baseline

HUNTER X 1.9.0 is a local Python signer with a browser dashboard. It ranks Liberty V3 routes for PNS, DEX, LEND and HEX, spends PCOCK, keeps native PLS for gas, verifies the configured Liberty factory/router/Quoter, records one tracked position, and exits from a fresh Quoter result. It currently supports one open tracked position at a time.

The 1.9.1 candidate adds \`https://rpc.libertyswap.finance\` between PublicNode and the official PulseChain RPC. An endpoint is only selected after chain ID 369, factory/router/Quoter bytecode and router/Quoter \`factory()\` bindings pass the existing verification. It is a candidate endpoint, not yet independently proven faster or more reliable.

### Supplied 1.9.0 DEX position snapshot

The report dated **2027-01-01 03:21:43 UTC** is internally consistent:

| Item | Reported value |
|---|---:|
| Target | DEX |
| Actual PCOCK entry cost | 3,262.923442765856 PCOCK |
| Current slippage-adjusted exit quote | 3,225.492553949150 PCOCK |
| Unrealized estimate | −37.430888816706 PCOCK |
| Estimated return | −1.147% |
| Recovery exit floor | 3,279.238059979685 PCOCK |
| PLS balance / protected floor | 548,778.46 / 250,000 |
| Pending transaction | none |
| Router verification | passed |

The required amount is the saved cost multiplied by 1.005, i.e. the configured **+0.50% recovery floor**. The position was already older than the 30-minute checkpoint and underwater, so the agent had latched its recovery rule. The reported +1.00% configured ceiling does not override that recovery floor. This is not evidence of realized profit; it is an unrealized Quoter estimate before native PLS gas. Do not discard or rewrite the position ledger to make a new strategy easier.

## 2. PCOCK becomes a real trade target

PCOCK cannot be bought with PCOCK itself. Its executable market must be a distinct pair such as **PCOCK/WPLS**:

- **Buy PCOCK:** spend WPLS; receive PCOCK.
- **Sell PCOCK:** spend PCOCK; receive WPLS.
- **Native PLS:** remains gas-only and the 250,000 PLS protected floor remains untouched.
- **Funding dependency:** the wallet needs WPLS inventory to execute PCOCK trades. The existing dashboard report does not show a WPLS balance, so do not assume the wallet is funded for this leg. Add WPLS balance/decimals/readiness to the wallet snapshot and dashboard before enabling the tile.
- Do not silently wrap native PLS or cross the reserve to manufacture WPLS. Any later wrap action must use a separately defined trade allocation, not the gas floor.

### Quote-aware position ledger

Every position must explicitly store:

\`\`\`json
{
  "target": "PCOCK",
  "quote_asset": "WPLS",
  "amount_raw": "...",
  "cost_raw": "...",
  "route": {"tokens": ["WPLS", "PCOCK"], "fees": [500], "pairs": ["..."]}
}
\`\`\`

The example route is illustrative only; the actual pool, fee tier and route must be read and verified live. For legacy positions with no \`quote_asset\`, migrate them as \`PCOCK\`-quoted positions. This preserves the supplied open DEX position. Exits, cash-outs, partial-sale reconciliation, P/L labels and reports must use the position's quote asset—not a global assumption that all proceeds are PCOCK.

**Release gate:** the PCOCK tile stays visible but execution-disabled until the WPLS balance, exact canonical Liberty V3 PCOCK/WPLS pool, buy quote and reverse sell quote all pass. Do not treat a DexScreener reference price as an execution quote.

## 3. Low-volume mode — five smaller sequential cycles

The phrase “5× as much” must not become five times the exposure. In the first low-volume release, use **five smaller sequential tickets**, not five simultaneous positions:

- Normal mode: up to 90% of available quote inventory per entry, within the existing 90% deployment ceiling.
- Low-volume mode: one fifth of the normal permitted allocation per round trip. With a 90% setting, that is an **18% ticket**. After a confirmed exit, recycle the returned quote asset and evaluate the next ticket.
- The five tickets are an activity/turnover design target, not a guarantee of five completed trades per hour or five profitable fills. The engine remains single-position until multi-position accounting is designed and tested separately.
- The unused 82% remains uncommitted during an 18% ticket. Do not multiply an 18% ticket by five concurrently without an explicit aggregate portfolio allocator.

### Market regime model

Use rolling local history rather than a fixed arbitrary volume cutoff. Calculate low-volume regime from the market's own recent distributions, including 5m USD volume, 5m turnover, transaction count, liquidity/depth, 1m/5m/15m returns, acceleration and buy/sell pressure. Require enough fresh samples to classify the regime. Missing or stale data means **observe / no entry**, not zero-volume confidence.

A useful initial research hypothesis is to mark a pair low-volume when its 5m turnover/volume is below its own rolling 20th percentile while the pool still satisfies the absolute liquidity and transaction-activity floors. Tune the percentile from replay/backtest results; do not treat 20th percentile as a proven profitable value.

### Smaller targets must be cost-aware

The current 1.9.0 engine's weak-flow target is +2.00%; low-volume mode should research a smaller target band, initially **+0.50% to +1.00%**, but must not simply lower the threshold and start trading. Compute the exit threshold from a fresh, full reverse-route Quoter result, with the selected slippage cap applied. Before enabling any low-volume ticket, estimate and deduct:

1. both route legs' pool fees and price impact (captured through complete route quotes);
2. configured slippage buffer on execution;
3. gas for entry, exit and any required approvals, converted into the position's quote asset;
4. any optional builder bid/tip when using a private bundle.

Only trade when the *quote-denominated expected net edge after those costs and a configurable safety buffer* remains positive. If the gas-to-quote conversion or route quote is unavailable, disable low-volume execution for that route. Keep the existing 0.04% slippage ceiling; never widen it silently.

## 4. Market intelligence and size optimization

1. Rank complete executable routes using live volume, turnover, liquidity depth, transaction confidence, buy/sell pressure, multi-horizon momentum, acceleration, quote freshness and full-route Quoter output. Retain the component scores in the report so a decision can be audited.
2. Optimize trade size against price impact. Use a bounded search (binary search for a monotonic feasible boundary; ternary/Brent-style search only where the objective is demonstrably unimodal) over actual Quoter outputs. The objective is **expected quote-denominated net profit after gas and fees**, not token price change or gross output.
3. Test each candidate at several order sizes and retain the size whose expected net edge is strongest without violating the liquidity/impact budget. Do not use a size optimizer to bypass the global 90% deployment cap.
4. Preserve rolling pair history across restarts and report sample count, freshness and model version. Avoid using stale or missing values as if they were measured.
5. Add inventory-aware scoring. PCOCK/PCOCK-quoted targets and PCOCK/WPLS target trades use separate quote inventories; the ranker must not compare raw quote amounts of PCOCK and WPLS as if they were the same unit.

## 5. Multi-DEX route graph — research before execution

The first executable route remains Liberty V3. Build a verified venue registry before considering additional venues:

| Venue / source | Useful role | Required gate before use |
|---|---|---|
| Liberty V3 | Existing trusted execution path and PCOCK/WPLS target pair | Existing factory, router, Quoter, pool, fee and liquidity verification |
| PulseX V2 | Candidate source/destination for cross-DEX price dislocations | Verify mainnet factory/router bytecode, token composition, pool math, fee model and exact buy/sell calls on chain |
| PHUX | Balancer V2-style vault liquidity and possible flash-loan research | Verify live Vault address, token balances, flash-loan fee, callback and repayment rules on chain; never assume a flash loan is free |
| 9mm / other V2 or V3 venues | Additional pool graph nodes | Discover official deployment data; verify every router, factory, pool and swap math before quoting |
| Piteas / aggregators | Route discovery and quote comparison | Use quotes as candidates only; simulate and independently validate the final on-chain route |

PulseChain documentation lists PulseX V2 mainnet router \`0x165C3410fC91EF562C50559f7d2289fEbed552d9\` and factory \`0x29eA7545DEf87022BAdc76323F373EA1e707C523\`. These are discovery references, not a substitute for code/factory verification at runtime. The same docs say PulseX V1 was replaced by V2 due to a liquidity-provider fee-calculation bug; do not add V1 to the execution graph.

### Preferred new edges

- **Cross-DEX spatial arbitrage:** buy on one verified venue and sell on another only when a complete round-trip simulation produces positive quote-denominated edge after both pool fees, price impact, gas and execution risk.
- **Back-run arbitrage:** observe a large swap, simulate the post-swap state, and submit a transaction that trades only after that triggering swap. Do not rely on guessed reserve changes or an off-chain price comparison.
- **Liquidity-aware rebalancing:** route between PCOCK/WPLS, target/PCOCK and target/WPLS pools only when the graph's actual quotes support a net edge.

Do not copy the attached Ethereum Uniswap-V2 sandwich bot's transaction strategy or Flashbots execution assumptions into PulseChain.

## 6. Optional private back-run path — Vouch builder

The attached notes' categorical claim that PulseChain has no MEV-Boost/searcher path is outdated. Vouch currently documents a PulseChain builder/searcher endpoint at \`https://builder.vouch.run\` accepting \`eth_sendBundle\` requests. Searcher authentication uses an EIP-191 signature over the request body hash and the signing address must be allowlisted by Vouch. A back-run bundle can include the triggering raw transaction followed by our back-run transaction; if the trigger lands elsewhere first, the bundle fails atomically. A successful HTTP response is only bundle acceptance, not inclusion.

Recommended treatment:

- Keep this entirely optional and OFF by default.
- First build a read-only pending-transaction observer and a local simulation/replay harness.
- Use a separate, empty searcher authentication key for the relay signature; it must not be the funded trading key.
- Request allowlisting before attempting submission.
- Simulate the entire trigger + back-run sequence against the intended block; require positive end-balance delta in the quote asset after gas and builder bid.
- Enforce explicit max bid, max gas, quote-asset profit floor, expiry and rate limits. The Vouch docs currently state a 30 requests / 2 seconds rate limit and up to 64 transactions per bundle; re-check these values at implementation time.
- Never add sandwiching or victim-slippage exploitation. Restrict this module to user-beneficial arbitrage/back-runs and liquidations that pass all simulation gates.

Vouch's docs state that the builder scores value sent to \`block.coinbase\`, including direct transfers and priority fees, and recommend a direct coinbase payment. These costs must be part of the profitability calculation. 369Scanner reports limited relay block coverage (around 11% in its 2026-10 page), which is a third-party snapshot, not a guarantee. Measure current delivered blocks and actual acceptance/inclusion rates before allowing this route to influence live allocation.

## 7. Node and feed progression

- Immediate step: retain the three independently verified HTTPS RPC candidates in 1.9.1. Record per-endpoint chain ID, head height, response latency, error rate and last verified time. Do not switch to an RPC based only on a lower ping.
- Add WSS head and pool-log subscriptions only after validating that the chosen provider supports the required PulseChain methods and reconnect behavior. PublicNode documents HTTPS and WSS endpoints, but method availability and pending-transaction visibility must be tested per provider.
- Longer-term: evaluate a local PulseChain execution node with a private TxPool/mempool feed and local state access. Erigon documents TxPool as a local mempool API; PulseChain's exact supported client/version, sync requirements and mainnet flags must be verified before installation. Keep admin/private APIs bound to loopback or a protected LAN, never expose them publicly.
- Use local EVM simulation (Revm or a verified client simulation API) for candidate swaps, state overrides, dynamic transfer behavior and transaction sequencing. Simulation must use the actual target block state and route bytecode; a successful simulation does not guarantee inclusion or fill.

## 8. Dashboard experience

Keep the existing dark, animated driver-cockpit identity, but make every visual encode a real state:

- A PCOCK/WPLS trade tile and separate WPLS inventory/readiness indicator.
- A prominent strategy-regime instrument: NORMAL / LOW-VOLUME / NO-TRADE, with confidence, sample count and the specific market metrics causing the state.
- Five visual tranche markers for low-volume mode; the active one shows 18% ticket size, while the dashboard continuously displays the aggregate 90% ceiling.
- Quote-aware position P/L: show the quote asset (PCOCK or WPLS), actual cost, slippage-adjusted exit quote, gas estimate, net target and timestamp. Never label WPLS returns as PCOCK.
- Multi-venue route comparison only after independent verification. Distinguish indicative market data from signer-confirmed Quoter output.
- Retain prominent Cash Out, Stop and adjustable target controls. Manual controls must never silently alter the automated risk settings.
- Respect reduced-motion settings and keep the page responsive and usable.

## 9. Migration and hard safety requirements

- Preserve the current open DEX position. Migration default for legacy \`position.json\` entries is \`quote_asset="PCOCK"\`. Do not rewrite its cost, quantity, open timestamp, entry transaction or recovery flag.
- Do not allow a new 1.10 agent to open a new trade while a pending transaction is uncertain or an old tracked position cannot be reconciled.
- Native PLS stays above the 250,000 PLS floor. No auto-wrap of gas-reserve PLS.
- Maximum aggregate deployed trading inventory remains 90% across all assets and quote currencies. No “90% per lane” multiplication.
- The 0.04% slippage cap remains user-controlled and cannot be widened by the strategy model.
- Exact factory, token composition, fee tier, pool code, active liquidity, Quoter output and reverse-route verification are mandatory on every trade.
- P/L must distinguish estimates from realized fills and include quote asset. Show native gas separately and convert it when enough verified data exists.
- If a quote source, RPC, balance, receipt, gas estimate or simulation is uncertain, pause entry. For uncertain broadcast status, reconcile the transaction before sending a replacement.
- Never claim an edge is profitable until it has positive realized net results across independent repeated samples after all costs.

## 10. Release gates and measurable experiments

1. Unit tests for quote-asset-aware route reversal, cost basis, P/L, cash-out, partial-sale reconciliation and legacy position migration.
2. Mocked route tests for PCOCK/WPLS buy and sell; test token order, quote denomination and WPLS balance sufficiency.
3. Low-volume ticket tests: 90% total cap, 18% per sequential ticket, no concurrent exposure multiplication, and no trade when the gas/quote conversion is unavailable.
4. Replay tests over recorded blocks: normal mode versus low-volume mode, including no-trade windows, failed quotes, thin pools and RPC outages.
5. Differential simulation tests against actual transaction receipts for price impact, transfer taxes, pool fees and gas.
6. Paper-mode trials with a fixed observation window. Report trade count, win rate, mean/median net return, profit factor, max drawdown, time in position, fees, failed/reverted transactions, missed opportunities and confidence intervals.
7. Only consider live activation after paper results and tiny dedicated-wallet tests are independently repeatable. Never promote a heuristic merely because it generated more trades.

**Success metric:** cumulative realized quote-denominated net profit after swaps, slippage, gas, approvals and any builder bids, with drawdown and capital-at-risk reported alongside it. More transactions or higher gross volume alone are not success.

## 11. Research sources for the developer AI

These sources are research inputs, not approval to import third-party signing code:

- [HUNTER X repository](https://github.com/Shizbox/Shizbox)
- [PulseChain MCP — research-first tools](https://github.com/DavidFeder/pulsechain-mcp) — starts research-only; wallet mode has no spend caps or confirmation gates, so keep it read-only.
- [OpenPulsechain analytics and safety platform](https://github.com/openpulsechain/public) — market/security context and indexing; its scheduled indexers are not a real-time execution feed.
- [Rust MEV Builder](https://github.com/syafiqeil/rust-mev-builder) — Ethereum/Uniswap-V2 sandwich example; take only general simulation/size-search concepts, not its chain-specific execution design.
- [Unofficial PulseChain developer docs](https://hexpulse.info/docs/) — verify every deployment against live chain state.
- [PulseX mainnet deployments](https://hexikani.github.io/pulsechain-docs/pulsex.html)
- [Erigon TxPool documentation](https://docs.erigon.tech/fundamentals/modules/txpool)
- [Vouch searcher bundle documentation](https://vouch.run/docs/mev_stack/searchers.html)
- [Vouch Orderflow Hub documentation](https://vouch.run/docs/mev_stack/orderflow_hub.html)
- [369Scanner bot / relay monitoring](https://www.369scanner.com/bots) — third-party telemetry; use it as a signal to verify, not as an authority or guarantee.
- [PublicNode PulseChain RPC documentation](https://pulsechain.publicnode.com/) — HTTPS and WSS endpoint reference.

## 12. Explicitly out of scope for the first 1.10 release

- Five simultaneous independent signer positions. First deliver five *sequential* small tickets with one tracked position; add concurrency only after a portfolio ledger and global exposure allocator pass their tests.
- Automatic flash-loan deployment or new executor contracts.
- Copying unreviewed YouTube/GitHub bot code, hardcoding unverified CREATE2 hashes, custom Yul/Huff executors, or assuming a PHUX flash loan is free.
- Public-mempool sandwiching, front-running and victim-slippage exploitation.
- Automatic spending of PLS above/below the gas reserve without a separately agreed WPLS funding design.

**Implementation order:** finish/merge the 1.9.1 RPC foundation → add quote-asset-aware PCOCK/WPLS support and preserve legacy DEX position accounting → build low-volume sequential tranche mode with gas-aware net targets → improve feed/node/simulation → prototype multi-DEX arbitrage and optional private back-runs in paper mode → only then consider any live enablement.
