# Pre-registration amendments

This file records changes to `docs/protocol/preregistration.md`. Amendments are appended below; each edit to the normative page must record old and new sha256 and a reason of at least 80 characters.

## Amendment

- date: 2026-11-26
- old_sha256: 3aa22226b3ec325c1ee5ebcf3f098a84b340fa68f44004db48c08701ec4ac602
- new_sha256: 9dd29f15ba1d013b79e525e9130793f87fb70999820b6a80fbecf46b63396690
- reason: Before any holdout task is authored, the confirmatory exam is one combined holdout of 742 tasks and the training sizes are the nested prefixes 500, 1000, 2000, 4000, 8000, and 16000 from starts 500, 1000, and 2000. Area labels stay on examples for the mix and are not separate powered exams.

## Amendment

- date: 2026-11-26
- old_sha256: 9dd29f15ba1d013b79e525e9130793f87fb70999820b6a80fbecf46b63396690
- new_sha256: a56c884dc588b24049adab0ee4005a97270bbc18dcfd97fa50e95f6d57cc0658
- reason: Final second-review sync, revised in place: independent 742 holdout ontology, canonical audit 53,676→16,211 labeled + 34,247 review, 996 conflicting-label groups (2,093 review rows), ≥16,000 clean-admitted gate, mandatory seal-study path, fixed compute and randomness controls, sampled secondary validation, exact power 0.783839, and honest blockers.

## Amendment

- date: 2026-11-27
- old_sha256: a56c884dc588b24049adab0ee4005a97270bbc18dcfd97fa50e95f6d57cc0658
- new_sha256: 3a298f7fc38d240d83d3236bea312bac12336fcfd921fcb54a27c8097c7c1d94
- reason: Oracle admission on 2026-11-27 produced 15,014 clean examples, short of 16,000 because refusals.yaml statements are specified compiler rejections. The maximum prefix and clean-admitted floor drop from 16,000 to 14,000 before holdout authoring, leaving 1,014 admitted examples above the cap for later rejects. The confirmatory contrast is 14,000 versus 500.

## Amendment

- date: 2026-11-28
- old_sha256: 6284e12659406b9cf271d6c5ae26db0e14c3a7800fd8f3370b2afa39848f7a8d
- new_sha256: da6f9462bab94f97e0b328aef7dca733cec7bb55270f21c4d7f8129c3f88c632
- reason: Two Phi-4 attempts at the Table 11 learning rate 0.0002 made the loss jump from about 1 to about 10 near update 45. The rate for these runs is 0.00002, one tenth of that column. Rank, alpha, warmup, and the 353-update budget are unchanged.

## Amendment

- date: 2026-12-06
- old_sha256: da6f9462bab94f97e0b328aef7dca733cec7bb55270f21c4d7f8129c3f88c632
- new_sha256: 757d20ab9880a44f0925f8ec92403f380868da140936768699bf8cb6fef89a60
- reason: PyTorch 2.15.0+rocm10.2.0, Transformers 5.24.1, and PEFT 0.22.0 imported in the local training environment, so the installed flag is true and the recorded ROCm build is 10.2.0. No training run was started.

## Amendment

- date: 2026-12-06
- old_sha256: 757d20ab9880a44f0925f8ec92403f380868da140936768699bf8cb6fef89a60
- new_sha256: e0b2866a7ec8c068f7ef7fbdd3164b26c7be46fe193629dec075d3b179d8f0a7
- reason: The experimental protocol was published on Zenodo as 10.5281/zenodo.24902281. The DOI is recorded after that upload. No holdout row was scored.
