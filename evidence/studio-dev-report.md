# Carbon Window Receipt: Hosted Test Report

**Network:** GenLayer Studio Dev, chain ID 61997. Test account funded by the Studio faucet; no mainnet funds. This report is not a Portal submission or proof of Portal eligibility.

**Contract:** 0x12f32b4Ea48E35e7Fa9b8adca6191446F052E76C
**Source SHA-256:** 24cd65d875c7c565c50e918a538ed4e1f67e02fabe05df11afa3550bacb48160

- [Deployment](https://explorer-studio-dev.genlayer.com/tx/0x26dc362a0a4d155565f979411d58eb69b944b872bc408c469ba096ab8d275feb): FINALIZED, GenVM SUCCESS, consensus accepted.
- [Attestation of 2025-01-15 UTC](https://explorer-studio-dev.genlayer.com/tx/0xd1aaa06fadc4ca792236a28f4ae77ddeee65478da510901cb2eaecd6b2dd7a97): FINALIZED, GenVM SUCCESS, majority agreement (3 agree; 2 idle).
- Finalized read: policy 225 gCO₂/kWh per slot, 224 maximum daily mean, and at least 4 consecutive qualifying slots. The latest-final current and explicit revision-1 reads returned the same receipt.

## Result

The attestation independently fetched the public NESO response in hosted consensus, with no web mocks. It recorded 48 slots, sum 10,717, mean 223.27 gCO₂/kWh, peak 249, and longest qualifying run of 11 slots (5 hours 30 minutes). The policy passed. The observation digest matched the earlier independent Direct Mode replay of the live NESO response.

SHA-256 of the ordered observation: 538770c9d1f9493197744772d72c1f363d987cba923761faccc7b6ee12f8acd7

The bad-evidence, conflicting-record and revision-idempotency tests were local. On the hosted preview we tested one historical observation, not an artificial source change or a full public mainnet rollout. The Portal form was not submitted and acceptance of this preview explorer link by the category form was not verified.
