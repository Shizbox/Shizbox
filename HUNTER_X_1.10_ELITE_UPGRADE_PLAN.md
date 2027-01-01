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

## 13. RPC quorum, block-edge timing and state snapshots — expanded research

The newer infrastructure notes are useful as hypotheses, not as measured facts about this user's machine. HUNTER X must store provider configuration separately from source control and measure every endpoint from the machine where the signer runs.

### 13.1 Provider registry and read-race policy

Candidate endpoints to evaluate (never trust an endpoint only because its URL is listed):

| Provider | Candidate endpoint | Access / role | Required evidence |
|---|---|---|---|
| PublicNode | \`https://pulsechain-rpc.publicnode.com\` and \`wss://pulsechain-rpc.publicnode.com\` | Existing primary read candidate; WSS head/log feed candidate | Local p50/p95, error/429 rate, head lag, WSS delivery/gap/reconnect rate |
| PulseChain official | \`https://rpc.pulsechain.com\` | Independent fallback/read and eventual broadcast candidate | Same checks; verify chain 369 and block hashes |
| LibertySwap RPC | \`https://rpc.libertyswap.finance\` | Existing candidate from 1.9.1; runtime deployment checks remain mandatory | Reachability and latency still require runtime measurement |
| PulseChainStats | \`https://rpc.pulsechainstats.com\` | Optional read/broadcast candidate | Endpoint availability, chain 369, code checks, p50/p95 and current-head agreement |
| Dwellir | Keyed HTTPS/WSS PulseChain endpoint | Optional production subscription candidate; account/key required | Plan quota, authenticated WSS, request limits, head/log delivery and reconnect behavior |
| SwiftNodes | Keyed HTTP/WSS endpoint | Optional subscription and RPC candidate; API key required | Key-specific limits, subscription support, p50/p95, delivery gaps and reconnect behavior |

The provider list is not a ranking. PublicNode documents HTTP and WSS and describes its public endpoint as shared, rate-limited and best-effort. Dwellir documents PulseChain HTTPS/WSS and a free-tier quota of 20 responses/s up to 100,000/day; SwiftNodes documents keyed HTTP/WSS and a free-tier quota of 20 requests/s with a 250,000/month allowance. PulseChainStats has published a PulseChain RPC endpoint. These are vendor-published limits and can change; confirm the user's current account plan and local response behavior. None of these statements prove the lowest latency or best reliability from the user's home network. Measure it locally and preserve raw samples. Do not put API keys in GitHub files, dashboard source, exported reports, console messages or ChatGPT. Use a local-only settings file/environment variable and report a provider alias/hostname only.

For **read requests**, implement a bounded parallel race/probe using independent requests and strict per-provider timeouts. Maintain rolling samples for:
- request latency p50/p95/max and sample count;
- successes, timeouts, HTTP 429, JSON-RPC errors and connection failures;
- chain ID, head number, head hash, timestamp and age;
- lag versus the freshest quorum head;
- bytecode/factory/router/Quoter verification state;
- WSS connected state, last head received, head gaps, reconnect count and event lag.

Select a state snapshot by freshness and block-hash agreement, not by fastest response alone. A quick response from a node one or two blocks behind must not win. A provider reporting the same height but a different block hash is a fork/reorg warning and must be excluded until resolved. Reject or segregate snapshots older than the configured maximum lag. Keep an explicit \`UNKNOWN\` state when a provider cannot be measured.

A practical read quorum may require two independent providers to agree on chain ID, block number and block hash before using the snapshot for a high-value candidate. If only one provider is healthy, allow observation but do not relax any execution verification rule. Record why a provider was excluded.

For **transaction broadcast**, do not conflate request racing with read quorum. The initial 1.10 release should continue using one selected verified submit endpoint. A later controlled test may broadcast the *same already-signed raw transaction bytes* to multiple independent endpoints in parallel, after proving identical chain ID/nonce/hash and measuring duplicate-submission behavior. It must never sign two different transactions for the same intent, create a replacement while status is uncertain, or bypass receipt reconciliation. Broadcasting to more endpoints is not proof of faster inclusion.

### 13.2 WebSocket block-edge observer

Use WSS \`newHeads\` and, where supported, verified pool \`logs\` subscriptions to trigger a scan. WSS is a notification source, not a source of unquestioned state. On each new head:
1. Record provider, receive timestamp, header number, hash, parent hash and header timestamp.
2. Detect gaps, duplicate heads, out-of-order heads and parent-hash discontinuities.
3. Reconnect with bounded exponential backoff and re-subscribe; record the missing interval.
4. Query a block-pinned snapshot and verify its block hash before route analysis.
5. Re-check the target state at the chosen block before any simulation or transaction construction.

The “first 500 ms” is a measurable latency objective, not an assumption. PulseChain is generally described and currently observed at roughly 10-second block intervals, but intervals vary; some provider docs publish conflicting timing claims. Use local header timestamps and wall-clock arrival measurements rather than hard-coding either a 3-second or 10-second window. Report head-arrival-to-candidate-complete and candidate-complete-to-simulation-complete distributions. Public HTTP/WSS delivery cannot guarantee inclusion before the next competing transaction; a nominal 10-second interval does not grant a guaranteed full execution window.

### 13.3 Multicall3 snapshot batching

The canonical Multicall3 address proposed in the research notes is \`0xcA11bde05977b3631167028862bE2a173976CA11\`; published deployment data includes PulseChain mainnet. It must still pass chain ID, bytecode and method-return verification on the selected RPC at runtime.

Use Multicall3 to batch read-only calls such as pool token addresses, fee parameters, token decimals, reserves/balances, liquidity and selected oracle/quote state. Preserve one result row per call, including its target, calldata selector, success flag, decoded value and error. Split batches by configured gas and response-size budgets; do not assume a 100-call request always fits one provider's limits.

**Block identity matters:** \`aggregate3\` returns per-call success/return data but does not itself provide the snapshot block number/hash. Use a method that returns block metadata (for example \`blockAndAggregate\` / \`tryBlockAndAggregate\`) or pin the \`eth_call\` to an explicit block tag and independently verify that block's hash. Do not mix results from different block heights in one route graph. A batch failure is a failed snapshot, not an all-zero market.

Compare batched reserve reads against direct reads and canonical Quoter outputs on a sample of pools before relying on the batch decoder. Multicall improves transport efficiency; it does not replace exact swap simulation or pool validation.

### 13.4 Multi-DEX directed route graph and negative-cycle discovery

Build a directed graph from **verified pool edges**. Each directed edge must carry venue, chain, factory, pool address, token-in/out, decimals, fee tier read/verified from the actual venue, liquidity/depth, block number/hash, freshness and execution adapter. Rates are size-dependent; use spot/marginal rate only for candidate discovery.

For discovery, convert a normalized edge rate to a negative-log weight, conceptually:

\`weight = -ln(rate × (1 - feeRate))\`

A cycle whose summed marginal weights are negative is only a candidate. Run bounded cycle detection (Bellman-Ford or a strictly bounded SPFA implementation) with:
- explicit maximum 2–5 hops for initial research;
- maximum vertices/edges and wall-clock work budget;
- per-cycle no-repeat token rules, cycle extraction and deduplication;
- decimal normalization, token transfer behavior and exact fee handling;
- deterministic replay from a recorded block snapshot.

Do not call the graph “profitable” based on a negative marginal cycle. For each candidate, run exact pool/Quoter math at multiple bounded order sizes; measure gross output, price impact, all pool/protocol fees, transfer taxes, gas in the cycle's quote asset, builder bid if any, execution buffer and final quote-denominated net profit. Require complete cycle return to its start asset. Reject routes with stale, incomplete, non-canonical or mismatched block state. SPFA can have poor worst-case behavior; its work must be bounded and timeouts must fail closed.

Initial venue order:
1. Existing Liberty V3 execution path remains the sole live adapter.
2. Verify PulseX V2 contracts, token order, pool code, fee semantics and route simulation; then enable as paper-only graph edges.
3. Research 9mm V3 tiers and PHUX pools/vaults; add each only after verified deployment data and independent adapter tests.
4. Use Piteas/aggregator outputs as discovery hints only, not as proof of the route or fill price.

Do not add PulseX V1. Research found that V1 and V2 have the same stated 0.29% gross swap fee, but the split differs: the 0.22% LP / 0.07% protocol split is associated with V2; V1 has a reported fee-growth accounting issue that directs fee growth to the protocol. The supplied note incorrectly assigns the V2 split to V1. Treat both protocol rules and fee treatment as on-chain verification requirements, not hardcoded constants.

### 13.5 State-override simulations

State-override \`eth_call\` can be a useful stateless experiment where the specific RPC client supports the override parameter and the intended state/code override is valid. Support is not universal across providers and a call accepted by a node is not evidence that a transaction will execute identically in the target block. First test method support, override semantics and deterministic replay against a local fork or recorded block. Never let an unsupported state-override request silently fall back to an unmodified call. Report override support as provider-specific and keep the feature paper-only until differential tests against actual receipts pass.

### 13.6 PHUX flash-loan and executor-contract research

PHUX is described as Balancer V2-compatible, but that does **not** prove the PHUX Vault charges zero flash-loan fees. A zero-fee statement about canonical Balancer cannot be transferred to a fork. The PHUX Vault address found in unofficial developer documentation is a discovery reference only; verify live bytecode, Vault address, token balance, callback behavior, \`feeAmounts\`, repayment and protocol configuration directly on chain. Simulate fee changes, token taxes and revert behavior.

No flashloan borrower or custom multi-hop executor is in scope for 1.10 live execution. If researched later, the contract must enforce atomic repayment and a quote-asset \`minProfit\` after every fee and gas/builder cost; use an independent audit and a dedicated limited wallet. A reverted transaction still costs gas. “Atomic revert” protects principal inside the call, not transaction gas or operational risk.

### 13.7 Signing and key separation

Keep the private key out of the browser. HUNTER X's browser is a local dashboard; the Python signer and encrypted local keystore remain the signing boundary. Do not copy the suggested in-memory browser burner key/WebCrypto scheme into the UI. Browser-side encryption is not a hardware security boundary, and automatic signing removes the wallet popup but does not remove key-extraction or malware risk. Use a dedicated wallet, exact approvals, a local encrypted keystore, strict PLS gas floor and per-trade spend caps.

Optional private-bundle work stays separate from ordinary RPC execution. A future relay client must use an isolated relay-authentication key, never the funded signer key, and must remain off until allowlisting, exact trigger+backrun replay, max bid, expiry, inclusion and final balance delta are all independently validated. Do not implement public-mempool sandwiching or front-running.

## 14. Evidence hierarchy and research-source corrections

Classify every finding as one of:
- **Observed:** captured from the user's actual runtime, including timestamp and block identity.
- **Verified on chain:** exact contract/code/state read at a stated block.
- **Reproduced:** deterministic replay or test result with inputs and outputs.
- **Hypothesis:** reasoned candidate not yet measured.
- **Unavailable:** requested evidence not collected.
- **Rejected:** failed a named gate, with the precise reason.

Do not silently turn unavailable into zero, failed into a result, quote into a fill, HTTP acceptance into bundle inclusion, or a market price into executable P/L.

Research notes to retain:
- PublicNode documents PulseChain HTTPS and WSS endpoints; the existence of WSS does not establish low event latency or pending-transaction visibility from this PC.
- Dwellir and SwiftNodes offer keyed access and plan-dependent rates. Their advertised limits/monitoring are not a substitute for local p50/p95 and error measurements. Keep provider API keys local and out of the report.
- PulseChainStats has published an RPC endpoint; add it only as a candidate after runtime verification.
- Multicall3 is deployed on PulseChain per published deployment data, but runtime code and method tests remain mandatory.
- PulseX V1/V2 fee split distinction above must be tested from the actual pool and protocol semantics.
- PHUX's Balancer V2 compatibility alone does not prove zero flash-loan fees.
- The Rust MEV example remains Ethereum/Uniswap-specific. Borrow simulation and bounded sizing concepts only; do not port its sandwich strategy.
- PulseChain MCP and OpenPulsechain analytics remain read-only/context sources; scheduled indexers are not block-edge execution feeds.

## 15. Next-run research packet — what the ChatGPT report must tell us

The report must let the next analysis answer: what did the agent observe, at what block and time, what did it quote, what did it reject, why did it choose or not choose a trade, what actually filled, and what net result was realized? It must remain a bounded paste to fit one ChatGPT message.

### 15.1 Mandatory compact report fields

1. **Build/session:** agent/dashboard version, build commit, chain ID, session start/end, run duration, last update age, market scan age and sample count.
2. **Safety state:** wallet short address, signer online, router verification, autopilot, busy/reason, pending hash/uncertain state, protected PLS floor and current PLS.
3. **Inventory:** balances for every trade/quote asset (including WPLS when enabled), decimals, quote asset, free/locked/untracked amounts, current position and allocation against the one global 90% cap.
4. **Position ledger:** target, quote asset, raw/decimal amount, actual input cost, entry receipt/block, route path/venue/fees/pools, opened time, tracked baseline, balance mismatch and partial-disposal reconciliation.
5. **Exit economics:** current reverse-route quote, slippage-adjusted proceeds, required floor, gross/net estimate and quote asset; gas estimate/conversion; adaptive target reason; distinguish unrealized Quoter estimate from realized receipt P/L.
6. **Market candidates:** up to six ranked candidates, with pair/pool and venue IDs, token path, exact fee tier, liquidity/depth, 1m/5m/15m return, acceleration, buys/sells, volume, turnover, buy pressure, data age, score/components, Quoter output, candidate size and quote denomination.
7. **Rejected candidates/no-trade reasons:** count by gate and a small sample of rejection codes (stale block, no pool, wrong factory, invalid fee, low liquidity, low activity, tax/transfer behavior, quote fail, slippage, gas conversion unavailable, net edge <= buffer, stale data, simulation fail). No entry must have a reason, not just “nothing happened.”
8. **RPC and feed:** provider alias/host without credential; chain ID, head number/hash, latency samples/p50/p95, error/429/timeout counts, head skew; WSS state, newest head age, event lag, gaps/reconnects.
9. **Snapshot:** Multicall3 address verification, method used, call count, success/fail count, block number/hash and direct-read cross-check result.
10. **Graph/research:** venues verified/active, pool and edge counts, cycles tested, full-route quote sizes, gas-inclusive net result, simulation result and why each candidate was rejected.
11. **Execution lifecycle:** each tx hash, side, route, requested amount, actual token balance delta, receipt block/status, actual gas, pool fees if known, actual quote received, realized quote-denominated net P/L; no secrets and no full raw signed transactions.
12. **Experiment summary:** hypothesis ID/version, treatment/control, samples, fills, wins/losses, mean/median net bps, profit factor, drawdown, time in position, fees/gas, slippage, failure/revert counts, missed opportunities and confidence/limitations.

### 15.2 Report privacy and size policy

- The paste report target is **7,200 characters maximum** for a single ChatGPT message. Always include a measured final character count and a stable report end marker.
- Priority order when trimming: build/safety/position/exit → realized transactions → top candidates → no-trade reasons → RPC and snapshot health → graph experiment summary → recent events. Never truncate the position, pending-transaction state, errors or end marker to save space.
- Keep up to six compact candidate rows and up to five representative rejection examples; aggregate all remaining counts.
- Report unavailable fields as \`NOT_CAPTURED\` or \`NOT_IMPLEMENTED\`, not zero.
- Do not include private keys, seed phrases, keystore contents/passwords, local pairing tokens, API keys, auth headers, raw signed transaction bytes, full personal address or filesystem secrets. Use wallet shortening and provider aliases.
- If one report cannot carry every route or transaction, include the summary and top evidence only; store detailed local diagnostic history separately and offer a manually generated export only when explicitly requested. Do not silently grow the paste beyond its hard cap.

### 15.3 Hypothesis registry and experiment discipline

Every proposed optimization gets a stable hypothesis ID, version, exact change, baseline/control, observation interval, eligible pairs/venues, sample count, success metric, stop condition and evidence link. Change one material variable at a time where possible. A higher trade count is not proof of greater edge. Keep hypotheses such as provider race, WSS block-edge response, Multicall batching, low-volume 18% tickets, SPFA cycle discovery, state overrides and PHUX flash loans separate so we can tell which one helped or hurt.

**1.9.2 implementation note:** the current increment adds parallel, read-only HTTP probes every 60 seconds for PublicNode, LibertySwap, official PulseChain and PulseChainStats, plus optional Dwellir/SwiftNodes endpoints supplied through local HTTPS environment variables. The report carries per-provider chain/head identity, latency, rolling p50/p95, head lag/skew and error/429/timeout counters. These probes do not change the signer execution RPC or route selection. WSS delivery/reconnect metrics, Multicall3 snapshots, cross-DEX graph cycles and structured no-trade rejection counters remain future 1.10 work and are explicitly marked unavailable. Do not infer these modules already exist or that any measured RPC is automatically trusted for execution.

### 14.1 Source references for this research addendum

- [PublicNode PulseChain RPC gateway](https://pulsechain.publicnode.com/) — official HTTPS/WSS endpoint names, shared-node limits and chain ID.
- [Dwellir PulseChain RPC documentation](https://www.dwellir.com/docs/pulsechain) — endpoint form, plan quotas and account/key requirements.
- [SwiftNodes PulseChain RPC](https://swiftnodes.io/pulsechain-rpc) — keyed HTTP/WSS endpoint forms and advertised plan limits.
- [PulseChainStats RPC announcement](https://www.pulsechainstats.com/blog/article/pulsechainstats-rpc-fast-decentralized-public-pulsechain-rpc-node-chain-id-369) — published endpoint candidate.
- [Codex PulseChain explorer](https://scan.codex.io/pls) — current chain facts and block-time display; use header timestamps in the agent as runtime evidence.
- [Multicall3 deployment registry](https://github.com/protofire/multicall3/blob/main/deployments.json) — published address deployments; runtime code/method checks remain required.
- [PulseX fee analysis with on-chain transaction checks](https://cryptospecting.com/pulsex/fees/) — 0.29% gross fee for V1/V2; the 0.22% LP / 0.07% protocol split is V2, while V1's protocol fee-growth accounting differs.
- [PHUX unofficial deployment documentation](https://hexikani.github.io/pulsechain-docs/phux.html) and [Balancer V2 flash-loan documentation](https://docs-v2.balancer.fi/reference/contracts/flash-loans.html) — context only; canonical Balancer fee behavior does not prove PHUX fork fee behavior.
