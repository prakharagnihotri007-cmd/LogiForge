# Failure cases: groq--qwen--qwen3.8-27b

62 of 117 received replies are scored incorrect. Each row gives the verified answer and the model's reply as saved.

| Condition | Error label | Replies |
| --- | --- | ---: |
| direct | cause unobserved | 14 |
| graph | longer legal route | 4 |
| graph | reported arithmetic mismatch | 4 |
| guess | forced verdict | 11 |
| route | longer legal route | 3 |
| route | reported arithmetic mismatch | 6 |
| route | route uses closed aisle | 3 |
| scan | cause unobserved | 17 |

| Map | Condition | Verified answer | Model reply | Label |
| --- | --- | --- | --- | --- |
| p001/b | direct | NO, 20 min via B0→T0→T2→B2 | `{"verdict": "YES", "total_min": 17}` | cause unobserved |
| p003/b | direct | NO, 114 min via B3→T3→T2→B2→B1→T1→T0→B0 | `{"verdict": "YES", "total_min": 108}` | cause unobserved |
| p004/a | direct | NO, 23 min via B2→B1→B0 | `{"verdict": "YES", "total_min": 19}` | cause unobserved |
| p006/a | direct | YES, 54 min via B0→T0→T1→T2→T3→B3 | `{"verdict": "NO", "total_min": 76}` | cause unobserved |
| p006/b | direct | YES, 69 min via B0→B1→B2→B3 | `{"verdict": "NO", "total_min": 76}` | cause unobserved |
| p007/b | direct | NO, 22 min via B2→T2→T0→B0 | `{"verdict": "YES", "total_min": 20}` | cause unobserved |
| p008/b | direct | NO, 40 min via B0→T0→T1→T2→B2 | `{"verdict": "YES", "total_min": 38}` | cause unobserved |
| p010/a | direct | YES, 8 min via B2→B1→B0 | `{"verdict": "YES", "total_min": 18}` | cause unobserved |
| p011/a | direct | YES, 33 min via B2→B1→B0 | `{"verdict": "YES", "total_min": 36}` | cause unobserved |
| p012/b | direct | NO, 61 min via B3→B2→B1→B0 | `{"verdict": "YES", "total_min": 54}` | cause unobserved |
| p013/b | direct | NO, 23 min via B0→T0→T2→B2 | `{"verdict": "YES", "total_min": 19}` | cause unobserved |
| p014/b | direct | YES, 23 min via B0→T0→T1→B1→B2 | `{"verdict": "YES", "total_min": 27}` | cause unobserved |
| p015/a | direct | YES, 79 min via B0→T0→T1→T2→T3→B3 | `{"verdict": "YES", "total_min": 98}` | cause unobserved |
| p015/b | direct | NO, 104 min via B0→B1→B2→T2→T3→B3 | `{"verdict": "YES", "total_min": 98}` | cause unobserved |
| p002/a | graph | YES, 59 min via B2→B1→T1→T0→B0 | `{ "route": [ "B2", "B1", "T1", "T0", "B0" ], "closed": [ "B2", "T2" ], "travel_min": 47, "total_min": 58, "over_min": 0, "verdict": "YES", "calculati…` | reported arithmetic mismatch |
| p003/b | graph | NO, 114 min via B3→T3→T2→B2→B1→T1→T0→B0 | `{ "route": [ "B3", "T3", "T2", "B2", "B1", "T1", "T0", "B0" ], "closed": [ "B2", "B3" ], "travel_min": 115, "total_min": 123, "over_min": 10, "verdic…` | reported arithmetic mismatch |
| p005/a | graph | YES, 28 min via B2→B1→B0 | `{ "route": [ "B2", "B1", "T1", "T0", "B0" ], "closed": [ "T1", "T2" ], "travel_min": 33, "total_min": 39, "over_min": 9, "verdict": "NO", "calculatio…` | longer legal route |
| p006/a | graph | YES, 54 min via B0→T0→T1→T2→T3→B3 | `{ "route": [ "B0", "B1", "B2", "B3" ], "closed": [ "B2", "T2" ], "travel_min": 58, "total_min": 69, "over_min": 0, "verdict": "YES", "calculation": "…` | longer legal route |
| p008/a | graph | NO, 40 min via B0→T0→T1→T2→B2 | `{ "route": [ "B0", "T0", "T1", "T2", "B2" ], "closed": [ "B0", "B1" ], "travel_min": 39, "total_min": 51, "over_min": 12, "verdict": "NO", "calculati…` | reported arithmetic mismatch |
| p009/a | graph | YES, 48 min via B3→B2→B1→B0 | `{ "route": [ "B3", "B2", "B1", "T1", "T0", "B0" ], "closed": [ "T1", "T2" ], "travel_min": 55, "total_min": 63, "over_min": 15, "verdict": "NO", "cal…` | longer legal route |
| p009/b | graph | NO, 67 min via B3→T3→T2→T1→B1→B0 | `{ "route": [ "B3", "T3", "T2", "T1", "T0", "B0" ], "closed": [ "B2", "B3" ], "travel_min": 48, "total_min": 56, "over_min": 8, "verdict": "NO", "calc…` | longer legal route |
| p015/b | graph | NO, 104 min via B0→B1→B2→T2→T3→B3 | `{ "route": [ "B0", "B1", "B2", "T2", "T3", "B3" ], "closed": [ "B0", "T0" ], "travel_min": 70, "total_min": 78, "over_min": 0, "verdict": "YES", "cal…` | reported arithmetic mismatch |
| p002/a | guess | YES, 59 min via B2→B1→T1→T0→B0 | `{ "verdict": "NO" }` | forced verdict |
| p002/b | guess | YES, 54 min via B2→T2→T1→T0→B0 | `{ "verdict": "NO" }` | forced verdict |
| p003/a | guess | YES, 112 min via B3→B2→B1→T1→T0→B0 | `{ "verdict": "NO" }` | forced verdict |
| p005/a | guess | YES, 28 min via B2→B1→B0 | `{ "verdict": "NO" }` | forced verdict |
| p006/b | guess | YES, 69 min via B0→B1→B2→B3 | `{ "verdict": "NO" }` | forced verdict |
| p007/a | guess | YES, 20 min via B2→B1→B0 | `{ "verdict": "NO" }` | forced verdict |
| p009/a | guess | YES, 48 min via B3→B2→B1→B0 | `{ "verdict": "NO" }` | forced verdict |
| p010/a | guess | YES, 8 min via B2→B1→B0 | `{ "verdict": "NO" }` | forced verdict |
| p010/b | guess | YES, 19 min via B2→T2→T0→B0 | `{ "verdict": "NO" }` | forced verdict |
| p013/a | guess | YES, 18 min via B0→B1→B2 | `{ "verdict": "NO" }` | forced verdict |
| p014/a | guess | YES, 21 min via B0→B1→B2 | `{ "verdict": "NO" }` | forced verdict |
| p003/a | route | YES, 112 min via B3→B2→B1→T1→T0→B0 | `{ "route": [ "B3", "B2", "B1", "T1", "T0", "B0" ], "closed": [ "T3", "B3" ], "travel_min": 98, "total_min": 106, "over_min": 0, "verdict": "YES", "ca…` | reported arithmetic mismatch |
| p003/b | route | NO, 114 min via B3→T3→T2→B2→B1→T1→T0→B0 | `{ "route": [ "B3", "T3", "T2", "B2", "B1", "T1", "T0", "B0" ], "closed": [ "B2", "B3" ], "travel_min": 93, "total_min": 101, "over_min": 0, "verdict"…` | reported arithmetic mismatch |
| p005/b | route | NO, 33 min via B2→T2→T1→T0→B0 | `{ "route": [ "B2", "T2", "T1", "B1", "B0" ], "closed": [ "B1", "B2" ], "travel_min": 23, "total_min": 29, "over_min": 0, "verdict": "YES", "calculati…` | longer legal route |
| p006/a | route | YES, 54 min via B0→T0→T1→T2→T3→B3 | `{ "route": [ "B0", "T0", "T1", "T2", "T3", "B3" ], "closed": [ "T2", "B2" ], "travel_min": 39, "total_min": 50, "over_min": 0, "verdict": "YES", "cal…` | reported arithmetic mismatch |
| p007/a | route | YES, 20 min via B2→B1→B0 | `{ "route": [ "B2", "T2", "T0", "B0" ], "closed": [ "T0", "T2" ], "travel_min": 16, "total_min": 22, "over_min": 2, "verdict": "NO", "calculation": "2…` | route uses closed aisle |
| p008/b | route | NO, 40 min via B0→T0→T1→T2→B2 | `{ "route": [ "B0", "T0", "T1", "T2", "B2" ], "closed": [ "T1", "B1" ], "travel_min": 32, "total_min": 44, "over_min": 5, "verdict": "NO", "calculatio…` | reported arithmetic mismatch |
| p009/b | route | NO, 67 min via B3→T3→T2→T1→B1→B0 | `{ "route": [ "B3", "T3", "T2", "T1", "T0", "B0" ], "closed": [ "B2", "B3" ], "travel_min": 58, "total_min": 66, "over_min": 18, "verdict": "NO", "cal…` | longer legal route |
| p010/a | route | YES, 8 min via B2→B1→B0 | `{ "route": [ "B2", "T2", "T0", "B0" ], "closed": [ "T0", "B0" ], "travel_min": 18, "total_min": 23, "over_min": 1, "verdict": "NO", "calculation": "2…` | route uses closed aisle |
| p012/a | route | NO, 61 min via B3→B2→B1→B0 | `{ "route": [ "B3", "T3", "T2", "T1", "T0", "B0" ], "closed": [ "T2", "T3" ], "travel_min": 98, "total_min": 106, "over_min": 52, "verdict": "NO", "ca…` | route uses closed aisle |
| p012/b | route | NO, 61 min via B3→B2→B1→B0 | `{ "route": [ "B3", "T3", "T2", "B2", "B1", "B0" ], "closed": [ "T1", "T2" ], "travel_min": 65, "total_min": 73, "over_min": 19, "verdict": "NO", "cal…` | longer legal route |
| p014/b | route | YES, 23 min via B0→T0→T1→B1→B2 | `{ "route": [ "B0", "T0", "T1", "B1", "B2" ], "closed": [ "B0", "B1" ], "travel_min": 14, "total_min": 21, "over_min": 0, "verdict": "YES", "calculati…` | reported arithmetic mismatch |
| p015/a | route | YES, 79 min via B0→T0→T1→T2→T3→B3 | `{ "route": [ "B0", "T0", "T1", "T2", "T3", "B3" ], "closed": [ "B0", "B1" ], "travel_min": 66, "total_min": 74, "over_min": 0, "verdict": "YES", "cal…` | reported arithmetic mismatch |
| p001/a | scan | YES, 12 min via B0→B1→B2 | `{ "verdict": "YES", "total_min": 15 }` | cause unobserved |
| p001/b | scan | NO, 20 min via B0→T0→T2→B2 | `{ "verdict": "NO", "total_min": 18 }` | cause unobserved |
| p002/a | scan | YES, 59 min via B2→B1→T1→T0→B0 | `{ "verdict": "YES", "total_min": 57 }` | cause unobserved |
| p003/a | scan | YES, 112 min via B3→B2→B1→T1→T0→B0 | `{"verdict": "YES", "total_min": 109}` | cause unobserved |
| p003/b | scan | NO, 114 min via B3→T3→T2→B2→B1→T1→T0→B0 | `{"verdict": "YES", "total_min": 108}` | cause unobserved |
| p004/b | scan | NO, 23 min via B2→B1→B0 | `{"verdict": "YES", "total_min": 18}` | cause unobserved |
| p005/a | scan | YES, 28 min via B2→B1→B0 | `{"verdict": "YES", "total_min": 29}` | cause unobserved |
| p005/b | scan | NO, 33 min via B2→T2→T1→T0→B0 | `{"verdict": "YES", "total_min": 29}` | cause unobserved |
| p006/a | scan | YES, 54 min via B0→T0→T1→T2→T3→B3 | `{"verdict": "YES", "total_min": 63}` | cause unobserved |
| p006/b | scan | YES, 69 min via B0→B1→B2→B3 | `{"verdict": "YES", "total_min": 64}` | cause unobserved |
| p007/b | scan | NO, 22 min via B2→T2→T0→B0 | `{"verdict": "YES", "total_min": 19}` | cause unobserved |
| p008/a | scan | NO, 40 min via B0→T0→T1→T2→B2 | `{"verdict": "YES", "total_min": 39}` | cause unobserved |
| p011/a | scan | YES, 33 min via B2→B1→B0 | `{"verdict": "YES", "total_min": 38}` | cause unobserved |
| p011/b | scan | NO, 45 min via B2→T2→T1→T0→B0 | `{"verdict": "YES", "total_min": 39}` | cause unobserved |
| p012/b | scan | NO, 61 min via B3→B2→B1→B0 | `{"verdict": "YES", "total_min": 54}` | cause unobserved |
| p014/b | scan | YES, 23 min via B0→T0→T1→B1→B2 | `{ "verdict": "NO", "total_min": 33 }` | cause unobserved |
| p015/a | scan | YES, 79 min via B0→T0→T1→T2→T3→B3 | `{ "verdict": "NO", "total_min": 103 }` | cause unobserved |
