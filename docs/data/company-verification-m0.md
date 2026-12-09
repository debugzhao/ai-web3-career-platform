# 种子企业名录实测报告（M0）

- 实测时间（UTC）：2026-12-09 04:03:27
- 名录文件：`configs/companies.yaml`
- ATS 过滤：全部
- 耗时：132 秒；限速：每个域名 ≤ 1 次/秒，总并发 ≤ 3，超时 20 秒
- 判定口径：HTTP 200 且岗位数 ≥ 1 视为通过；只统计 `enabled: true` 的企业
- 生成命令：`uv run collectors/tools/verify_companies.py <名录> --report <报告路径>`（报告由脚本生成，请勿手改数字）

## 汇总

| 范围 | 启用企业数 | 实测通过 | 实测失败 | 岗位总数 |
|---|---|---|---|---|
| 合计 | 212 | 212 | 0 | 11053 |
| AI | 116 | 116 | 0 | 8504 |
| Web3 | 96 | 96 | 0 | 2549 |

### 按 ATS

| ATS | 启用企业数 | 实测通过 | 岗位总数 |
|---|---|---|---|
| greenhouse | 61 | 61 | 5247 |
| lever | 19 | 19 | 361 |
| ashby | 132 | 132 | 5445 |

### 按赛道

| 赛道（行业） | 启用企业数 | 岗位总数 |
|---|---|---|
| 基础模型（AI） | 28 | 2361 |
| Coding（AI） | 10 | 496 |
| Agent（AI） | 18 | 1180 |
| 应用（AI） | 24 | 902 |
| 基础设施（AI） | 36 | 3565 |
| CEX（Web3） | 12 | 1302 |
| 公链（Web3） | 26 | 290 |
| DeFi（Web3） | 8 | 81 |
| 钱包与托管（Web3） | 9 | 179 |
| 支付与稳定币（Web3） | 11 | 205 |
| 安全与数据（Web3） | 14 | 249 |
| 其他（Web3） | 16 | 243 |

## 实测失败的启用企业

无。

## 启用企业明细

| # | slug | 名称 | 行业 | 赛道 | ATS | ats_slug | HTTP | 岗位数 | 结果 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | artisan | Artisan | AI | Agent | ashby | artisan | 200 | 4 | 通过 |
| 2 | bland-ai | Bland AI | AI | Agent | ashby | bland | 200 | 15 | 通过 |
| 3 | cresta | Cresta | AI | Agent | greenhouse | cresta | 200 | 67 | 通过 |
| 4 | decagon | Decagon | AI | Agent | ashby | decagon | 200 | 90 | 通过 |
| 5 | e2b | E2B | AI | Agent | ashby | e2b | 200 | 19 | 通过 |
| 6 | glean | Glean | AI | Agent | greenhouse | gleanwork | 200 | 115 | 通过 |
| 7 | harvey | Harvey | AI | Agent | ashby | harvey | 200 | 349 | 通过 |
| 8 | observe-ai | Observe.AI | AI | Agent | greenhouse | observeai | 200 | 10 | 通过 |
| 9 | parloa | Parloa | AI | Agent | ashby | parloa | 200 | 42 | 通过 |
| 10 | perplexity | Perplexity | AI | Agent | ashby | perplexity | 200 | 146 | 通过 |
| 11 | polyai | PolyAI | AI | Agent | greenhouse | polyai | 200 | 9 | 通过 |
| 12 | relevance-ai | Relevance AI | AI | Agent | ashby | relevanceai | 200 | 1 | 通过 |
| 13 | retell-ai | Retell AI | AI | Agent | ashby | retell-ai | 200 | 11 | 通过 |
| 14 | rillet | Rillet | AI | Agent | ashby | rillet | 200 | 43 | 通过 |
| 15 | sierra | Sierra | AI | Agent | ashby | sierra | 200 | 200 | 通过 |
| 16 | sweep | Sweep | AI | Agent | ashby | sweep | 200 | 7 | 通过 |
| 17 | vapi | Vapi | AI | Agent | ashby | vapi | 200 | 5 | 通过 |
| 18 | writer | Writer | AI | Agent | ashby | writer | 200 | 47 | 通过 |
| 19 | coderabbit | CodeRabbit | AI | Coding | ashby | coderabbit | 200 | 65 | 通过 |
| 20 | cognition | Cognition | AI | Coding | ashby | cognition | 200 | 129 | 通过 |
| 21 | factory | Factory | AI | Coding | ashby | factory | 200 | 71 | 通过 |
| 22 | greptile | Greptile | AI | Coding | ashby | greptile | 200 | 19 | 通过 |
| 23 | lovable | Lovable | AI | Coding | ashby | lovable | 200 | 77 | 通过 |
| 24 | mintlify | Mintlify | AI | Coding | ashby | mintlify | 200 | 4 | 通过 |
| 25 | replit | Replit | AI | Coding | ashby | replit | 200 | 37 | 通过 |
| 26 | sourcegraph | Sourcegraph | AI | Coding | greenhouse | sourcegraph91 | 200 | 10 | 通过 |
| 27 | stackblitz | StackBlitz (Bolt.new) | AI | Coding | greenhouse | stackblitz | 200 | 3 | 通过 |
| 28 | vercel | Vercel | AI | Coding | greenhouse | vercel | 200 | 81 | 通过 |
| 29 | 1x-technologies | 1X Technologies | AI | 基础模型 | ashby | 1x | 200 | 123 | 通过 |
| 30 | aleph-alpha | Aleph Alpha | AI | 基础模型 | ashby | alephalpha | 200 | 7 | 通过 |
| 31 | anthropic | Anthropic | AI | 基础模型 | greenhouse | anthropic | 200 | 681 | 通过 |
| 32 | black-forest-labs | Black Forest Labs | AI | 基础模型 | ashby | black-forest-labs | 200 | 18 | 通过 |
| 33 | cartesia | Cartesia | AI | 基础模型 | ashby | cartesia | 200 | 23 | 通过 |
| 34 | character-ai | Character.AI | AI | 基础模型 | ashby | character | 200 | 13 | 通过 |
| 35 | cohere | Cohere | AI | 基础模型 | ashby | cohere | 200 | 108 | 通过 |
| 36 | elevenlabs | ElevenLabs | AI | 基础模型 | ashby | elevenlabs | 200 | 86 | 通过 |
| 37 | figure-ai | Figure AI | AI | 基础模型 | greenhouse | figureai | 200 | 100 | 通过 |
| 38 | hume-ai | Hume AI | AI | 基础模型 | ashby | hume-ai | 200 | 6 | 通过 |
| 39 | ideogram | Ideogram | AI | 基础模型 | ashby | ideogram | 200 | 2 | 通过 |
| 40 | imbue | Imbue | AI | 基础模型 | greenhouse | imbue | 200 | 2 | 通过 |
| 41 | inflection-ai | Inflection AI | AI | 基础模型 | greenhouse | inflectionai | 200 | 4 | 通过 |
| 42 | luma-ai | Luma AI | AI | 基础模型 | ashby | lumaai | 200 | 12 | 通过 |
| 43 | midjourney | Midjourney | AI | 基础模型 | ashby | midjourney | 200 | 12 | 通过 |
| 44 | openai | OpenAI | AI | 基础模型 | ashby | openai | 200 | 881 | 通过 |
| 45 | periodic-labs | Periodic Labs | AI | 基础模型 | ashby | periodic-labs | 200 | 28 | 通过 |
| 46 | physical-intelligence | Physical Intelligence | AI | 基础模型 | ashby | physicalintelligence | 200 | 44 | 通过 |
| 47 | pika | Pika | AI | 基础模型 | ashby | pika | 200 | 17 | 通过 |
| 48 | poolside | Poolside | AI | 基础模型 | ashby | poolside | 200 | 4 | 通过 |
| 49 | reflection-ai | Reflection AI | AI | 基础模型 | ashby | reflectionai | 200 | 39 | 通过 |
| 50 | reka-ai | Reka AI | AI | 基础模型 | ashby | reka | 200 | 3 | 通过 |
| 51 | sesame | Sesame | AI | 基础模型 | ashby | sesame | 200 | 17 | 通过 |
| 52 | stability-ai | Stability AI | AI | 基础模型 | greenhouse | stabilityai | 200 | 4 | 通过 |
| 53 | suno | Suno | AI | 基础模型 | ashby | suno | 200 | 51 | 通过 |
| 54 | thinking-machines-lab | Thinking Machines Lab | AI | 基础模型 | ashby | thinkingmachines | 200 | 59 | 通过 |
| 55 | twelve-labs | Twelve Labs | AI | 基础模型 | ashby | twelve-labs | 200 | 9 | 通过 |
| 56 | world-labs | World Labs | AI | 基础模型 | ashby | worldlabs | 200 | 8 | 通过 |
| 57 | anyscale | Anyscale | AI | 基础设施 | ashby | anyscale | 200 | 24 | 通过 |
| 58 | arize-ai | Arize AI | AI | 基础设施 | greenhouse | arizeai | 200 | 18 | 通过 |
| 59 | assemblyai | AssemblyAI | AI | 基础设施 | greenhouse | assemblyai | 200 | 18 | 通过 |
| 60 | baseten | Baseten | AI | 基础设施 | ashby | baseten | 200 | 114 | 通过 |
| 61 | braintrust | Braintrust | AI | 基础设施 | ashby | braintrust | 200 | 37 | 通过 |
| 62 | cerebras | Cerebras | AI | 基础设施 | ashby | cerebras | 200 | 109 | 通过 |
| 63 | coreweave | CoreWeave | AI | 基础设施 | greenhouse | coreweave | 200 | 324 | 通过 |
| 64 | crusoe | Crusoe | AI | 基础设施 | ashby | crusoe | 200 | 275 | 通过 |
| 65 | d-matrix | d-Matrix | AI | 基础设施 | ashby | d-matrix | 200 | 39 | 通过 |
| 66 | databricks | Databricks | AI | 基础设施 | greenhouse | databricks | 200 | 819 | 通过 |
| 67 | deepgram | Deepgram | AI | 基础设施 | ashby | deepgram | 200 | 38 | 通过 |
| 68 | etched | Etched | AI | 基础设施 | ashby | etched | 200 | 116 | 通过 |
| 69 | fireworks-ai | Fireworks AI | AI | 基础设施 | ashby | fireworks | 200 | 104 | 通过 |
| 70 | invisible-technologies | Invisible Technologies | AI | 基础设施 | greenhouse | invisibletech | 200 | 19 | 通过 |
| 71 | labelbox | Labelbox | AI | 基础设施 | greenhouse | labelbox | 200 | 14 | 通过 |
| 72 | lambda | Lambda | AI | 基础设施 | ashby | lambda | 200 | 113 | 通过 |
| 73 | langchain | LangChain | AI | 基础设施 | ashby | langchain | 200 | 104 | 通过 |
| 74 | lightmatter | Lightmatter | AI | 基础设施 | greenhouse | lightmatter | 200 | 84 | 通过 |
| 75 | lightning-ai | Lightning AI | AI | 基础设施 | greenhouse | lightningai | 200 | 51 | 通过 |
| 76 | llamaindex | LlamaIndex | AI | 基础设施 | ashby | llamaindex | 200 | 5 | 通过 |
| 77 | mercor | Mercor | AI | 基础设施 | ashby | mercor | 200 | 100 | 通过 |
| 78 | modal | Modal | AI | 基础设施 | ashby | modal | 200 | 63 | 通过 |
| 79 | nebius | Nebius | AI | 基础设施 | greenhouse | nebius | 200 | 341 | 通过 |
| 80 | ollama | Ollama | AI | 基础设施 | ashby | ollama | 200 | 6 | 通过 |
| 81 | pinecone | Pinecone | AI | 基础设施 | ashby | pinecone | 200 | 9 | 通过 |
| 82 | sambanova | SambaNova | AI | 基础设施 | greenhouse | sambanovasystems | 200 | 100 | 通过 |
| 83 | scale-ai | Scale AI | AI | 基础设施 | greenhouse | scaleai | 200 | 160 | 通过 |
| 84 | skypilot | SkyPilot | AI | 基础设施 | ashby | skypilot | 200 | 11 | 通过 |
| 85 | snorkel-ai | Snorkel AI | AI | 基础设施 | greenhouse | snorkelai | 200 | 38 | 通过 |
| 86 | surge-ai | Surge AI | AI | 基础设施 | ashby | surge-ai | 200 | 36 | 通过 |
| 87 | tenstorrent | Tenstorrent | AI | 基础设施 | greenhouse | tenstorrent | 200 | 144 | 通过 |
| 88 | together-ai | Together AI | AI | 基础设施 | greenhouse | togetherai | 200 | 86 | 通过 |
| 89 | turing | Turing | AI | 基础设施 | greenhouse | turing | 200 | 30 | 通过 |
| 90 | unstructured | Unstructured | AI | 基础设施 | ashby | unstructured | 200 | 4 | 通过 |
| 91 | vast-ai | Vast.ai | AI | 基础设施 | ashby | vastai | 200 | 10 | 通过 |
| 92 | weaviate | Weaviate | AI | 基础设施 | ashby | weaviate | 200 | 2 | 通过 |
| 93 | abridge | Abridge | AI | 应用 | ashby | abridge | 200 | 33 | 通过 |
| 94 | ambience-healthcare | Ambience Healthcare | AI | 应用 | ashby | ambiencehealthcare | 200 | 17 | 通过 |
| 95 | clay | Clay | AI | 应用 | ashby | claylabs | 200 | 61 | 通过 |
| 96 | descript | Descript | AI | 应用 | greenhouse | descript | 200 | 11 | 通过 |
| 97 | elicit | Elicit | AI | 应用 | ashby | elicit | 200 | 13 | 通过 |
| 98 | exa | Exa | AI | 应用 | ashby | exa | 200 | 76 | 通过 |
| 99 | fathom-health | Fathom Health | AI | 应用 | ashby | fathom | 200 | 1 | 通过 |
| 100 | gamma | Gamma | AI | 应用 | ashby | gamma | 200 | 18 | 通过 |
| 101 | granola | Granola | AI | 应用 | ashby | granola | 200 | 22 | 通过 |
| 102 | hedra | Hedra | AI | 应用 | ashby | hedra | 200 | 9 | 通过 |
| 103 | helsing | Helsing | AI | 应用 | greenhouse | helsing | 200 | 171 | 通过 |
| 104 | hex | Hex | AI | 应用 | ashby | hex | 200 | 46 | 通过 |
| 105 | heygen | HeyGen | AI | 应用 | greenhouse | heygen | 200 | 19 | 通过 |
| 106 | isomorphic-labs | Isomorphic Labs | AI | 应用 | greenhouse | isomorphiclabs | 200 | 41 | 通过 |
| 107 | krea | Krea | AI | 应用 | ashby | krea | 200 | 15 | 通过 |
| 108 | otter-ai | Otter.ai | AI | 应用 | greenhouse | otterai | 200 | 14 | 通过 |
| 109 | recursion | Recursion | AI | 应用 | greenhouse | recursionpharmaceuticals | 200 | 23 | 通过 |
| 110 | speak | Speak | AI | 应用 | ashby | speak | 200 | 31 | 通过 |
| 111 | synthesia | Synthesia | AI | 应用 | ashby | synthesia | 200 | 22 | 通过 |
| 112 | tavus | Tavus | AI | 应用 | ashby | tavus | 200 | 19 | 通过 |
| 113 | typeface | Typeface | AI | 应用 | greenhouse | typeface | 200 | 16 | 通过 |
| 114 | waabi | Waabi | AI | 应用 | lever | waabi | 200 | 72 | 通过 |
| 115 | wayve | Wayve | AI | 应用 | ashby | wayve | 200 | 144 | 通过 |
| 116 | you-com | You.com | AI | 应用 | greenhouse | youcom | 200 | 8 | 通过 |
| 117 | binance | Binance | Web3 | CEX | greenhouse | binance | 200 | 223 | 通过 |
| 118 | bitpanda | Bitpanda | Web3 | CEX | greenhouse | bitpanda | 200 | 25 | 通过 |
| 119 | bitvavo | Bitvavo | Web3 | CEX | ashby | bitvavo | 200 | 14 | 通过 |
| 120 | blockchain-com | Blockchain.com | Web3 | CEX | greenhouse | blockchain | 200 | 38 | 通过 |
| 121 | bybit | Bybit | Web3 | CEX | greenhouse | bybit | 200 | 155 | 通过 |
| 122 | coinbase | Coinbase | Web3 | CEX | greenhouse | coinbase | 200 | 255 | 通过 |
| 123 | crypto-com | Crypto.com | Web3 | CEX | lever | crypto | 200 | 104 | 通过 |
| 124 | gate-io | Gate.io | Web3 | CEX | lever | gate | 200 | 24 | 通过 |
| 125 | gemini | Gemini | Web3 | CEX | greenhouse | gemini | 200 | 7 | 通过 |
| 126 | kraken | Kraken | Web3 | CEX | ashby | kraken.com | 200 | 49 | 通过 |
| 127 | okx | OKX | Web3 | CEX | greenhouse | okx | 200 | 402 | 通过 |
| 128 | river | River | Web3 | CEX | ashby | river | 200 | 6 | 通过 |
| 129 | 0x | 0x | Web3 | DeFi | ashby | 0x | 200 | 4 | 通过 |
| 130 | aave-labs | Aave Labs | Web3 | DeFi | lever | aavelabs | 200 | 15 | 通过（Lever EU 节点） |
| 131 | kamino | Kamino | Web3 | DeFi | ashby | kamino | 200 | 7 | 通过 |
| 132 | morpho | Morpho | Web3 | DeFi | ashby | morpho | 200 | 12 | 通过 |
| 133 | ondo-finance | Ondo Finance | Web3 | DeFi | greenhouse | ondofinance | 200 | 23 | 通过 |
| 134 | securitize | Securitize | Web3 | DeFi | greenhouse | securitize | 200 | 10 | 通过 |
| 135 | superstate | Superstate | Web3 | DeFi | lever | superstate | 200 | 3 | 通过 |
| 136 | uniswap-labs | Uniswap Labs | Web3 | DeFi | ashby | uniswap | 200 | 7 | 通过 |
| 137 | alchemy | Alchemy | Web3 | 公链 | ashby | alchemy | 200 | 14 | 通过 |
| 138 | aptos-labs | Aptos Labs | Web3 | 公链 | greenhouse | aptoslabs | 200 | 7 | 通过 |
| 139 | arbitrum-foundation | Arbitrum Foundation | Web3 | 公链 | lever | arbitrumfoundation | 200 | 4 | 通过 |
| 140 | ava-labs | Ava Labs | Web3 | 公链 | ashby | ava-labs | 200 | 9 | 通过 |
| 141 | aztec-labs | Aztec Labs | Web3 | 公链 | ashby | aztec-labs | 200 | 1 | 通过 |
| 142 | blockdaemon | Blockdaemon | Web3 | 公链 | ashby | blockdaemon | 200 | 1 | 通过 |
| 143 | blockstream | Blockstream | Web3 | 公链 | ashby | blockstream | 200 | 44 | 通过 |
| 144 | eigen-labs | Eigen Labs | Web3 | 公链 | ashby | eigen-labs | 200 | 1 | 通过 |
| 145 | fuel-labs | Fuel Labs | Web3 | 公链 | lever | fuellabs | 200 | 1 | 通过 |
| 146 | helius | Helius | Web3 | 公链 | ashby | helius | 200 | 8 | 通过 |
| 147 | injective-labs | Injective Labs | Web3 | 公链 | ashby | injective | 200 | 9 | 通过 |
| 148 | jito-labs | Jito Labs | Web3 | 公链 | ashby | jito-labs | 200 | 3 | 通过 |
| 149 | layerzero-labs | LayerZero Labs | Web3 | 公链 | greenhouse | layerzerolabs | 200 | 2 | 通过 |
| 150 | matter-labs | Matter Labs | Web3 | 公链 | ashby | matter-labs | 200 | 4 | 通过 |
| 151 | mysten-labs | Mysten Labs | Web3 | 公链 | ashby | mystenlabs | 200 | 9 | 通过 |
| 152 | offchain-labs | Offchain Labs | Web3 | 公链 | lever | offchainlabs | 200 | 10 | 通过 |
| 153 | op-labs | OP Labs | Web3 | 公链 | ashby | oplabs | 200 | 4 | 通过 |
| 154 | polygon-labs | Polygon Labs | Web3 | 公链 | ashby | polygon-labs | 200 | 7 | 通过 |
| 155 | quicknode | QuickNode | Web3 | 公链 | ashby | quicknode | 200 | 3 | 通过 |
| 156 | ripple | Ripple | Web3 | 公链 | greenhouse | ripple | 200 | 99 | 通过 |
| 157 | ritual | Ritual | Web3 | 公链 | greenhouse | ritual | 200 | 15 | 通过 |
| 158 | starknet-foundation | Starknet Foundation | Web3 | 公链 | ashby | starknetfoundation | 200 | 4 | 通过 |
| 159 | stellar-development-foundation | Stellar Development Foundation | Web3 | 公链 | ashby | stellar | 200 | 20 | 通过 |
| 160 | succinct | Succinct | Web3 | 公链 | ashby | succinct | 200 | 1 | 通过 |
| 161 | trilitech | TriliTech (Tezos) | Web3 | 公链 | ashby | trilitech | 200 | 4 | 通过 |
| 162 | wormhole-labs | Wormhole Labs | Web3 | 公链 | ashby | wormholelabs | 200 | 6 | 通过 |
| 163 | a16z-crypto | a16z crypto | Web3 | 其他 | ashby | a16z-crypto | 200 | 1 | 通过 |
| 164 | amber-group | Amber Group | Web3 | 其他 | lever | ambergroup | 200 | 3 | 通过 |
| 165 | animoca-brands | Animoca Brands | Web3 | 其他 | lever | animocabrands | 200 | 12 | 通过 |
| 166 | b2c2 | B2C2 | Web3 | 其他 | greenhouse | b2c2 | 200 | 3 | 通过 |
| 167 | falconx | FalconX | Web3 | 其他 | greenhouse | falconx | 200 | 17 | 通过 |
| 168 | flowdesk | Flowdesk | Web3 | 其他 | greenhouse | flowdesk | 200 | 11 | 通过 |
| 169 | galaxy-digital | Galaxy Digital | Web3 | 其他 | greenhouse | galaxydigitalservices | 200 | 57 | 通过 |
| 170 | gsr | GSR | Web3 | 其他 | greenhouse | gsrmarkets | 200 | 8 | 通过 |
| 171 | immutable | Immutable | Web3 | 其他 | lever | immutable | 200 | 3 | 通过 |
| 172 | jump-trading | Jump Trading | Web3 | 其他 | greenhouse | jumptrading | 200 | 75 | 通过 |
| 173 | keyrock | Keyrock | Web3 | 其他 | ashby | keyrock | 200 | 14 | 通过 |
| 174 | magic-eden | Magic Eden | Web3 | 其他 | ashby | magiceden | 200 | 2 | 通过 |
| 175 | opensea | OpenSea | Web3 | 其他 | ashby | opensea | 200 | 2 | 通过 |
| 176 | paradigm | Paradigm | Web3 | 其他 | ashby | paradigm | 200 | 4 | 通过 |
| 177 | polymarket | Polymarket | Web3 | 其他 | ashby | polymarket | 200 | 29 | 通过 |
| 178 | sorare | Sorare | Web3 | 其他 | ashby | sorare | 200 | 2 | 通过 |
| 179 | allium | Allium | Web3 | 安全与数据 | ashby | allium | 200 | 9 | 通过 |
| 180 | blockworks | Blockworks | Web3 | 安全与数据 | ashby | blockworks | 200 | 3 | 通过 |
| 181 | cantina | Cantina (Spearbit) | Web3 | 安全与数据 | ashby | cantina | 200 | 21 | 通过 |
| 182 | certik | CertiK | Web3 | 安全与数据 | lever | certik | 200 | 28 | 通过 |
| 183 | coingecko | CoinGecko | Web3 | 安全与数据 | lever | coingecko | 200 | 8 | 通过 |
| 184 | coinmarketcap | CoinMarketCap | Web3 | 安全与数据 | lever | coinmarketcap | 200 | 8 | 通过 |
| 185 | dune | Dune | Web3 | 安全与数据 | ashby | dune | 200 | 1 | 通过 |
| 186 | elliptic | Elliptic | Web3 | 安全与数据 | ashby | elliptic | 200 | 23 | 通过 |
| 187 | gauntlet | Gauntlet | Web3 | 安全与数据 | lever | gauntlet | 200 | 3 | 通过 |
| 188 | kaiko | Kaiko | Web3 | 安全与数据 | lever | kaiko | 200 | 2 | 通过（Lever EU 节点） |
| 189 | merkle-science | Merkle Science | Web3 | 安全与数据 | lever | merklescience | 200 | 25 | 通过 |
| 190 | notabene | Notabene | Web3 | 安全与数据 | ashby | notabene | 200 | 3 | 通过 |
| 191 | openzeppelin | OpenZeppelin | Web3 | 安全与数据 | greenhouse | openzeppelin | 200 | 6 | 通过 |
| 192 | trm-labs | TRM Labs | Web3 | 安全与数据 | ashby | trm-labs | 200 | 109 | 通过 |
| 193 | brale | Brale | Web3 | 支付与稳定币 | ashby | brale | 200 | 3 | 通过 |
| 194 | bvnk | BVNK | Web3 | 支付与稳定币 | greenhouse | bvnk | 200 | 46 | 通过 |
| 195 | codex | Codex (stablecoin) | Web3 | 支付与稳定币 | ashby | codex | 200 | 6 | 通过 |
| 196 | coinflow | Coinflow | Web3 | 支付与稳定币 | ashby | coinflow | 200 | 18 | 通过 |
| 197 | lightspark | Lightspark | Web3 | 支付与稳定币 | ashby | lightspark | 200 | 8 | 通过 |
| 198 | mesh | Mesh | Web3 | 支付与稳定币 | greenhouse | mesh | 200 | 23 | 通过 |
| 199 | moonpay | MoonPay | Web3 | 支付与稳定币 | lever | moonpay | 200 | 22 | 通过 |
| 200 | paxos | Paxos | Web3 | 支付与稳定币 | ashby | paxos | 200 | 25 | 通过 |
| 201 | plasma | Plasma | Web3 | 支付与稳定币 | ashby | plasma | 200 | 4 | 通过 |
| 202 | rain | Rain | Web3 | 支付与稳定币 | ashby | rain | 200 | 46 | 通过 |
| 203 | strike | Strike | Web3 | 支付与稳定币 | greenhouse | strike | 200 | 4 | 通过 |
| 204 | anchorage-digital | Anchorage Digital | Web3 | 钱包与托管 | lever | anchorage | 200 | 14 | 通过 |
| 205 | bitgo | BitGo | Web3 | 钱包与托管 | greenhouse | bitgo | 200 | 55 | 通过 |
| 206 | consensys | Consensys (MetaMask) | Web3 | 钱包与托管 | greenhouse | consensys | 200 | 11 | 通过 |
| 207 | fireblocks | Fireblocks | Web3 | 钱包与托管 | greenhouse | fireblocks | 200 | 35 | 通过 |
| 208 | ledger | Ledger | Web3 | 钱包与托管 | ashby | ledger | 200 | 18 | 通过 |
| 209 | para | Para (Capsule) | Web3 | 钱包与托管 | ashby | capsule | 200 | 4 | 通过 |
| 210 | phantom | Phantom | Web3 | 钱包与托管 | ashby | phantom | 200 | 19 | 通过 |
| 211 | trust-wallet | Trust Wallet | Web3 | 钱包与托管 | ashby | trust-wallet | 200 | 10 | 通过 |
| 212 | turnkey | Turnkey | Web3 | 钱包与托管 | ashby | turnkey | 200 | 13 | 通过 |

## 已禁用企业及原因

`enabled: false` 的企业本次不请求接口，原因取自名录的 `note` 字段：

| slug | 名称 | 行业 | ATS | ats_slug | 原因 |
|---|---|---|---|---|---|
| 1inch | 1inch | Web3 | lever | 1inch | lever 看板 `1inch` 存在但实测岗位数为 0（2026-12-09 探测） |
| augment-code | Augment Code | AI | greenhouse | augmentcomputing | greenhouse 看板 `augmentcomputing` 存在但实测岗位数为 0（2026-12-09 探测） |
| bitmex | BitMEX | Web3 | greenhouse | bitmex | greenhouse 看板 `bitmex` 存在但实测岗位数为 0（2026-12-09 探测） |
| celestia-labs | Celestia Labs | Web3 | lever | celestia | lever 看板 `celestia` 存在但实测岗位数为 0（2026-12-09 探测） |
| ethereum-foundation | Ethereum Foundation | Web3 | ashby | ethereum-foundation | ashby 看板 `ethereum-foundation` 存在但实测岗位数为 0（2026-12-09 探测） |
| fiddler-ai | Fiddler AI | AI | ashby | fiddler-ai | ashby 看板 `fiddler-ai` 存在但实测岗位数为 0（2026-12-09 探测） |
| figment | Figment | Web3 | greenhouse | figment | greenhouse 看板 `figment` 存在但实测岗位数为 0（2026-12-09 探测） |
| filecoin-foundation | Filecoin Foundation | Web3 | greenhouse | filecoinfoundation | greenhouse 看板 `filecoinfoundation` 存在但实测岗位数为 0（2026-12-09 探测） |
| messari | Messari | Web3 | greenhouse | messari | greenhouse 看板 `messari` 存在但实测岗位数为 0（2026-12-09 探测） |
| nansen | Nansen | Web3 | ashby | nansen | ashby 看板 `nansen` 存在但实测岗位数为 0（2026-12-09 探测） |
| near-foundation | NEAR Foundation | Web3 | greenhouse | nearfoundation | greenhouse 看板 `nearfoundation` 存在但实测岗位数为 0（2026-12-09 探测） |
| pip-labs | PIP Labs (Story Protocol) | Web3 | lever | piplabs | lever 看板 `piplabs` 存在但实测岗位数为 0（2026-12-09 探测） |
| polychain-capital | Polychain Capital | Web3 | greenhouse | polychaincapital | greenhouse 看板 `polychaincapital` 存在但实测岗位数为 0（2026-12-09 探测） |
| risk-labs | Risk Labs (Across, UMA) | Web3 | ashby | risklabs | ashby 看板 `risklabs` 存在但实测岗位数为 0（2026-12-09 探测） |
| safe-superintelligence | Safe Superintelligence | AI | ashby | ssi | ashby 看板 `ssi` 存在但实测岗位数为 0（2026-12-09 探测） |
| sei-foundation | Sei Foundation | Web3 | ashby | seifoundation | ashby 看板 `seifoundation` 存在但实测岗位数为 0（2026-12-09 探测） |
| shield-ai | Shield AI | AI | lever | shieldai | lever 看板 `shieldai` 存在但实测岗位数为 0（2026-12-09 探测） |
| solana-labs | Solana Labs | Web3 | ashby | solanalabs | ashby 看板 `solanalabs` 存在但实测岗位数为 0（2026-12-09 探测） |
| zerion | Zerion | Web3 | lever | zerion | lever 看板 `zerion` 存在但实测岗位数为 0（2026-12-09 探测） |
