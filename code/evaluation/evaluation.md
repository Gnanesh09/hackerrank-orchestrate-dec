# AdOracle evaluation

## 1. Sample regression (37 worked samples, every field)

Source: `code/runs/current/sample_output.csv`. Cases with every checked field matching: **28/37**.

| Field check | Matching cases |
|---|---|
| allocations | 37/37 |
| unallocated | 37/37 |
| decision_metrics | 37/37 |
| decision_metrics_extra_rows | 37/37 |
| evidence_refs_recall | 32/37 |
| evidence_refs_precision | 37/37 |
| comparisons_analyzed | 37/37 |
| comparisons_proposed | 37/37 |
| creative_recommendation_ads | 32/37 |
| rationale_present | 37/37 |
| test_budget_fields | 2/2 |

Prose fields are compared structurally (which ads, which comparison IDs, budget fields), not word for word.

| Case | Verdict | Differences |
|---|---|---|
| case_01 | PASS |  |
| case_02 | DIFF | evidence_refs_recall: 0.96 missing ['delivery_20'] |
| case_03 | PASS |  |
| case_04 | PASS |  |
| case_05 | PASS |  |
| case_06 | PASS |  |
| case_07 | PASS |  |
| case_08 | PASS |  |
| case_09 | PASS |  |
| case_10 | PASS |  |
| case_11 | PASS |  |
| case_12 | PASS |  |
| case_13 | PASS |  |
| case_14 | PASS |  |
| case_15 | DIFF | evidence_refs_recall: 0.95 missing ['delivery_249'] |
| case_16 | PASS |  |
| case_17 | PASS |  |
| case_18 | PASS |  |
| case_19 | PASS |  |
| case_20 | PASS |  |
| case_21 | PASS |  |
| case_22 | PASS |  |
| case_23 | PASS |  |
| case_24 | PASS |  |
| case_25 | PASS |  |
| case_26 | PASS |  |
| case_27 | PASS |  |
| case_28 | PASS |  |
| case_29 | DIFF | evidence_refs_recall: 0.95 missing ['delivery_481'] |
| case_30 | DIFF | creative_recommendation_ads: expected ['ad_137'] got ['ad_135'] |
| case_31 | PASS |  |
| case_32 | DIFF | creative_recommendation_ads: expected ['ad_102'] got [] |
| case_33 | DIFF | evidence_refs_recall: 0.75 missing ['ad_91', 'delivery_736']<br>creative_recommendation_ads: expected ['ad_85'] got [] |
| case_34 | DIFF | evidence_refs_recall: 0.75 missing ['video-segment_443', 'video-segment_444'] |
| case_35 | PASS |  |
| case_636 | DIFF | creative_recommendation_ads: expected ['ad_139'] got [] |
| case_637 | DIFF | creative_recommendation_ads: expected ['ad_139'] got [] |

## 2. Full run: one verdict per scored case

`output.csv`: 500 rows. pass 423, warn 77, fail 0. Judge model verdicts: 0 (not run, no key).

- **pass**: budget identity, caps, eligibility, evidence IDs and JSON shape hold, and the allocation equals an independent recomputation.
- **warn**: invariants hold, but a signed note or multi-delivery arm could change eligibility and was not model-reviewed, or the judge flagged prose.
- **fail**: an invariant is broken.

| Case | Verdict | Mode | Notes |
|---|---|---|---|
| case_36 | pass | deterministic |  |
| case_37 | pass | deterministic |  |
| case_38 | pass | deterministic |  |
| case_41 | pass | deterministic |  |
| case_43 | pass | deterministic |  |
| case_44 | pass | deterministic |  |
| case_46 | pass | deterministic |  |
| case_47 | pass | deterministic |  |
| case_48 | pass | deterministic |  |
| case_49 | pass | deterministic |  |
| case_50 | pass | deterministic |  |
| case_52 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement, multi_delivery_arm |
| case_54 | pass | deterministic |  |
| case_55 | pass | deterministic |  |
| case_57 | pass | deterministic |  |
| case_58 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_59 | pass | deterministic |  |
| case_60 | pass | deterministic |  |
| case_61 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_62 | pass | deterministic |  |
| case_63 | pass | deterministic |  |
| case_64 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_65 | pass | deterministic |  |
| case_67 | pass | deterministic |  |
| case_68 | pass | deterministic |  |
| case_70 | pass | deterministic |  |
| case_71 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_72 | pass | deterministic |  |
| case_73 | pass | deterministic |  |
| case_74 | pass | deterministic |  |
| case_75 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_76 | pass | deterministic |  |
| case_77 | pass | deterministic |  |
| case_78 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_80 | pass | deterministic |  |
| case_81 | pass | deterministic |  |
| case_82 | pass | deterministic |  |
| case_83 | pass | deterministic |  |
| case_85 | pass | deterministic |  |
| case_86 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_87 | pass | deterministic |  |
| case_88 | pass | deterministic |  |
| case_89 | pass | deterministic |  |
| case_90 | pass | deterministic |  |
| case_91 | pass | deterministic |  |
| case_93 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_94 | pass | deterministic |  |
| case_99 | pass | deterministic |  |
| case_100 | pass | deterministic |  |
| case_101 | pass | deterministic |  |
| case_102 | pass | deterministic |  |
| case_103 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_106 | pass | deterministic |  |
| case_107 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_109 | pass | deterministic |  |
| case_111 | pass | deterministic |  |
| case_112 | pass | deterministic |  |
| case_113 | pass | deterministic |  |
| case_114 | pass | deterministic |  |
| case_115 | pass | deterministic |  |
| case_116 | pass | deterministic |  |
| case_117 | pass | deterministic |  |
| case_118 | pass | deterministic |  |
| case_119 | pass | deterministic |  |
| case_121 | pass | deterministic |  |
| case_122 | pass | deterministic |  |
| case_123 | pass | deterministic |  |
| case_124 | pass | deterministic |  |
| case_126 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_127 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_128 | pass | deterministic |  |
| case_129 | pass | deterministic |  |
| case_131 | pass | deterministic |  |
| case_132 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_133 | pass | deterministic |  |
| case_134 | pass | deterministic |  |
| case_135 | pass | deterministic |  |
| case_138 | pass | deterministic |  |
| case_139 | pass | deterministic |  |
| case_140 | pass | deterministic |  |
| case_141 | pass | deterministic |  |
| case_142 | pass | deterministic |  |
| case_143 | pass | deterministic |  |
| case_145 | pass | deterministic |  |
| case_147 | pass | deterministic |  |
| case_148 | pass | deterministic |  |
| case_149 | pass | deterministic |  |
| case_150 | pass | deterministic |  |
| case_151 | pass | deterministic |  |
| case_152 | pass | deterministic |  |
| case_153 | pass | deterministic |  |
| case_155 | pass | deterministic |  |
| case_156 | pass | deterministic |  |
| case_157 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_158 | pass | deterministic |  |
| case_160 | pass | deterministic |  |
| case_161 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_162 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_164 | pass | deterministic |  |
| case_165 | pass | deterministic |  |
| case_166 | pass | deterministic |  |
| case_168 | pass | deterministic |  |
| case_169 | pass | deterministic |  |
| case_170 | pass | deterministic |  |
| case_171 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_172 | pass | deterministic |  |
| case_173 | pass | deterministic |  |
| case_175 | pass | deterministic |  |
| case_176 | pass | deterministic |  |
| case_177 | pass | deterministic |  |
| case_178 | pass | deterministic |  |
| case_179 | pass | deterministic |  |
| case_180 | pass | deterministic |  |
| case_182 | pass | deterministic |  |
| case_183 | pass | deterministic |  |
| case_184 | pass | deterministic |  |
| case_188 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_189 | pass | deterministic |  |
| case_190 | pass | deterministic |  |
| case_191 | pass | deterministic |  |
| case_192 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_193 | pass | deterministic |  |
| case_195 | pass | deterministic |  |
| case_196 | pass | deterministic |  |
| case_197 | pass | deterministic |  |
| case_198 | pass | deterministic |  |
| case_199 | pass | deterministic |  |
| case_200 | pass | deterministic |  |
| case_201 | pass | deterministic |  |
| case_202 | pass | deterministic |  |
| case_205 | pass | deterministic |  |
| case_207 | pass | deterministic |  |
| case_208 | pass | deterministic |  |
| case_209 | pass | deterministic |  |
| case_210 | pass | deterministic |  |
| case_211 | pass | deterministic |  |
| case_212 | pass | deterministic |  |
| case_213 | pass | deterministic |  |
| case_214 | pass | deterministic |  |
| case_215 | pass | deterministic |  |
| case_216 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_217 | pass | deterministic |  |
| case_218 | pass | deterministic |  |
| case_219 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_221 | pass | deterministic |  |
| case_222 | pass | deterministic |  |
| case_224 | pass | deterministic |  |
| case_225 | pass | deterministic |  |
| case_226 | pass | deterministic |  |
| case_227 | pass | deterministic |  |
| case_228 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_229 | pass | deterministic |  |
| case_231 | pass | deterministic |  |
| case_232 | pass | deterministic |  |
| case_233 | pass | deterministic |  |
| case_234 | pass | deterministic |  |
| case_235 | pass | deterministic |  |
| case_236 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_237 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_238 | pass | deterministic |  |
| case_240 | pass | deterministic |  |
| case_241 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_242 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_243 | pass | deterministic |  |
| case_244 | pass | deterministic |  |
| case_245 | pass | deterministic |  |
| case_246 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_247 | pass | deterministic |  |
| case_249 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_250 | pass | deterministic |  |
| case_251 | pass | deterministic |  |
| case_253 | pass | deterministic |  |
| case_254 | pass | deterministic |  |
| case_255 | pass | deterministic |  |
| case_256 | pass | deterministic |  |
| case_257 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_258 | pass | deterministic |  |
| case_260 | pass | deterministic |  |
| case_261 | pass | deterministic |  |
| case_263 | pass | deterministic |  |
| case_264 | pass | deterministic |  |
| case_265 | pass | deterministic |  |
| case_266 | pass | deterministic |  |
| case_267 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_268 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_270 | pass | deterministic |  |
| case_272 | pass | deterministic |  |
| case_273 | pass | deterministic |  |
| case_274 | pass | deterministic |  |
| case_275 | pass | deterministic |  |
| case_276 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_277 | pass | deterministic |  |
| case_281 | pass | deterministic |  |
| case_282 | pass | deterministic |  |
| case_283 | pass | deterministic |  |
| case_285 | pass | deterministic |  |
| case_287 | pass | deterministic |  |
| case_288 | pass | deterministic |  |
| case_289 | pass | deterministic |  |
| case_290 | pass | deterministic |  |
| case_291 | pass | deterministic |  |
| case_293 | pass | deterministic |  |
| case_294 | pass | deterministic |  |
| case_295 | pass | deterministic |  |
| case_296 | pass | deterministic |  |
| case_297 | pass | deterministic |  |
| case_298 | pass | deterministic |  |
| case_299 | pass | deterministic |  |
| case_300 | pass | deterministic |  |
| case_302 | pass | deterministic |  |
| case_303 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_304 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_305 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_306 | pass | deterministic |  |
| case_307 | pass | deterministic |  |
| case_308 | pass | deterministic |  |
| case_309 | pass | deterministic |  |
| case_311 | pass | deterministic |  |
| case_312 | pass | deterministic |  |
| case_313 | pass | deterministic |  |
| case_314 | pass | deterministic |  |
| case_315 | pass | deterministic |  |
| case_316 | pass | deterministic |  |
| case_317 | pass | deterministic |  |
| case_318 | pass | deterministic |  |
| case_319 | pass | deterministic |  |
| case_320 | pass | deterministic |  |
| case_322 | pass | deterministic |  |
| case_323 | pass | deterministic |  |
| case_325 | pass | deterministic |  |
| case_326 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_327 | pass | deterministic |  |
| case_328 | pass | deterministic |  |
| case_329 | pass | deterministic |  |
| case_330 | pass | deterministic |  |
| case_331 | pass | deterministic |  |
| case_332 | pass | deterministic |  |
| case_333 | pass | deterministic |  |
| case_334 | pass | deterministic |  |
| case_335 | pass | deterministic |  |
| case_336 | pass | deterministic |  |
| case_337 | pass | deterministic |  |
| case_339 | pass | deterministic |  |
| case_340 | pass | deterministic |  |
| case_342 | pass | deterministic |  |
| case_343 | pass | deterministic |  |
| case_346 | pass | deterministic |  |
| case_347 | pass | deterministic |  |
| case_348 | pass | deterministic |  |
| case_349 | pass | deterministic |  |
| case_350 | pass | deterministic |  |
| case_351 | pass | deterministic |  |
| case_352 | pass | deterministic |  |
| case_353 | pass | deterministic |  |
| case_354 | pass | deterministic |  |
| case_355 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_358 | pass | deterministic |  |
| case_359 | pass | deterministic |  |
| case_360 | pass | deterministic |  |
| case_361 | pass | deterministic |  |
| case_362 | pass | deterministic |  |
| case_364 | pass | deterministic |  |
| case_365 | pass | deterministic |  |
| case_366 | pass | deterministic |  |
| case_367 | pass | deterministic |  |
| case_370 | pass | deterministic |  |
| case_371 | pass | deterministic |  |
| case_372 | pass | deterministic |  |
| case_374 | pass | deterministic |  |
| case_375 | pass | deterministic |  |
| case_376 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_377 | pass | deterministic |  |
| case_378 | pass | deterministic |  |
| case_379 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_380 | pass | deterministic |  |
| case_382 | pass | deterministic |  |
| case_383 | pass | deterministic |  |
| case_384 | pass | deterministic |  |
| case_385 | pass | deterministic |  |
| case_386 | pass | deterministic |  |
| case_387 | pass | deterministic |  |
| case_388 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_389 | pass | deterministic |  |
| case_390 | pass | deterministic |  |
| case_391 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_392 | pass | deterministic |  |
| case_393 | pass | deterministic |  |
| case_394 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_395 | pass | deterministic |  |
| case_396 | pass | deterministic |  |
| case_397 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_398 | pass | deterministic |  |
| case_399 | pass | deterministic |  |
| case_400 | pass | deterministic |  |
| case_401 | pass | deterministic |  |
| case_402 | pass | deterministic |  |
| case_404 | pass | deterministic |  |
| case_406 | pass | deterministic |  |
| case_407 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_408 | pass | deterministic |  |
| case_409 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_411 | pass | deterministic |  |
| case_412 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_413 | pass | deterministic |  |
| case_414 | pass | deterministic |  |
| case_415 | pass | deterministic |  |
| case_416 | pass | deterministic |  |
| case_417 | pass | deterministic |  |
| case_418 | pass | deterministic |  |
| case_419 | pass | deterministic |  |
| case_421 | pass | deterministic |  |
| case_422 | pass | deterministic |  |
| case_423 | pass | deterministic |  |
| case_424 | pass | deterministic |  |
| case_425 | pass | deterministic |  |
| case_426 | pass | deterministic |  |
| case_427 | pass | deterministic |  |
| case_429 | pass | deterministic |  |
| case_430 | pass | deterministic |  |
| case_431 | pass | deterministic |  |
| case_432 | pass | deterministic |  |
| case_433 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_434 | pass | deterministic |  |
| case_435 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_436 | pass | deterministic |  |
| case_437 | pass | deterministic |  |
| case_438 | pass | deterministic |  |
| case_440 | pass | deterministic |  |
| case_441 | pass | deterministic |  |
| case_442 | pass | deterministic |  |
| case_443 | pass | deterministic |  |
| case_444 | pass | deterministic |  |
| case_446 | pass | deterministic |  |
| case_447 | pass | deterministic |  |
| case_448 | pass | deterministic |  |
| case_449 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_450 | pass | deterministic |  |
| case_451 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_452 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_453 | pass | deterministic |  |
| case_454 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_455 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_456 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_457 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement, multi_delivery_arm |
| case_458 | pass | deterministic |  |
| case_459 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_460 | pass | deterministic |  |
| case_461 | pass | deterministic |  |
| case_462 | pass | deterministic |  |
| case_463 | pass | deterministic |  |
| case_464 | pass | deterministic |  |
| case_465 | pass | deterministic |  |
| case_466 | pass | deterministic |  |
| case_467 | pass | deterministic |  |
| case_468 | pass | deterministic |  |
| case_469 | pass | deterministic |  |
| case_470 | pass | deterministic |  |
| case_471 | pass | deterministic |  |
| case_472 | pass | deterministic |  |
| case_473 | pass | deterministic |  |
| case_474 | pass | deterministic |  |
| case_477 | pass | deterministic |  |
| case_479 | pass | deterministic |  |
| case_480 | pass | deterministic |  |
| case_481 | pass | deterministic |  |
| case_482 | pass | deterministic |  |
| case_483 | pass | deterministic |  |
| case_484 | pass | deterministic |  |
| case_485 | pass | deterministic |  |
| case_486 | pass | deterministic |  |
| case_487 | pass | deterministic |  |
| case_488 | pass | deterministic |  |
| case_490 | pass | deterministic |  |
| case_491 | pass | deterministic |  |
| case_492 | pass | deterministic |  |
| case_494 | pass | deterministic |  |
| case_495 | pass | deterministic |  |
| case_497 | pass | deterministic |  |
| case_498 | pass | deterministic |  |
| case_499 | pass | deterministic |  |
| case_500 | pass | deterministic |  |
| case_501 | pass | deterministic |  |
| case_502 | pass | deterministic |  |
| case_503 | pass | deterministic |  |
| case_505 | pass | deterministic |  |
| case_507 | pass | deterministic |  |
| case_510 | pass | deterministic |  |
| case_512 | pass | deterministic |  |
| case_513 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_514 | pass | deterministic |  |
| case_515 | pass | deterministic |  |
| case_516 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_517 | pass | deterministic |  |
| case_518 | pass | deterministic |  |
| case_519 | pass | deterministic |  |
| case_520 | pass | deterministic |  |
| case_521 | pass | deterministic |  |
| case_522 | pass | deterministic |  |
| case_523 | pass | deterministic |  |
| case_525 | pass | deterministic |  |
| case_526 | pass | deterministic |  |
| case_528 | pass | deterministic |  |
| case_529 | pass | deterministic |  |
| case_531 | pass | deterministic |  |
| case_532 | pass | deterministic |  |
| case_533 | pass | deterministic |  |
| case_534 | pass | deterministic |  |
| case_535 | pass | deterministic |  |
| case_536 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_537 | pass | deterministic |  |
| case_538 | pass | deterministic |  |
| case_539 | pass | deterministic |  |
| case_541 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_542 | pass | deterministic |  |
| case_543 | pass | deterministic |  |
| case_544 | pass | deterministic |  |
| case_545 | pass | deterministic |  |
| case_546 | pass | deterministic |  |
| case_547 | pass | deterministic |  |
| case_548 | pass | deterministic |  |
| case_550 | pass | deterministic |  |
| case_551 | pass | deterministic |  |
| case_552 | pass | deterministic |  |
| case_553 | pass | deterministic |  |
| case_554 | pass | deterministic |  |
| case_555 | pass | deterministic |  |
| case_556 | pass | deterministic |  |
| case_557 | pass | deterministic |  |
| case_559 | pass | deterministic |  |
| case_561 | pass | deterministic |  |
| case_562 | pass | deterministic |  |
| case_565 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_567 | pass | deterministic |  |
| case_568 | pass | deterministic |  |
| case_569 | pass | deterministic |  |
| case_570 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_571 | pass | deterministic |  |
| case_572 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_573 | pass | deterministic |  |
| case_574 | pass | deterministic |  |
| case_575 | pass | deterministic |  |
| case_576 | pass | deterministic |  |
| case_577 | pass | deterministic |  |
| case_578 | pass | deterministic |  |
| case_579 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_580 | pass | deterministic |  |
| case_581 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_582 | pass | deterministic |  |
| case_584 | pass | deterministic |  |
| case_585 | pass | deterministic |  |
| case_586 | pass | deterministic |  |
| case_587 | pass | deterministic |  |
| case_588 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_589 | pass | deterministic |  |
| case_590 | pass | deterministic |  |
| case_591 | pass | deterministic |  |
| case_592 | pass | deterministic |  |
| case_593 | pass | deterministic |  |
| case_595 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_596 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_597 | pass | deterministic |  |
| case_598 | pass | deterministic |  |
| case_599 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_600 | pass | deterministic |  |
| case_601 | pass | deterministic |  |
| case_602 | pass | deterministic |  |
| case_603 | pass | deterministic |  |
| case_604 | pass | deterministic |  |
| case_605 | pass | deterministic |  |
| case_606 | pass | deterministic |  |
| case_607 | pass | deterministic |  |
| case_608 | pass | deterministic |  |
| case_609 | pass | deterministic |  |
| case_610 | warn | deterministic | signed text may affect eligibility and no model review ran: request_has_creative_requirement |
| case_611 | pass | deterministic |  |
| case_612 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_613 | pass | deterministic |  |
| case_614 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_617 | pass | deterministic |  |
| case_618 | pass | deterministic |  |
| case_619 | pass | deterministic |  |
| case_620 | pass | deterministic |  |
| case_621 | pass | deterministic |  |
| case_622 | pass | deterministic |  |
| case_624 | pass | deterministic |  |
| case_625 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_626 | pass | deterministic |  |
| case_627 | warn | deterministic | signed text may affect eligibility and no model review ran: limit_text_has_creative_requirement |
| case_628 | pass | deterministic |  |
| case_629 | pass | deterministic |  |
| case_631 | pass | deterministic |  |
| case_632 | pass | deterministic |  |
| case_634 | pass | deterministic |  |
| case_635 | pass | deterministic |  |
| case_638 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_639 | warn | deterministic | signed text may affect eligibility and no model review ran: multi_delivery_arm |
| case_640 | pass | deterministic |  |
| case_641 | pass | deterministic |  |
| case_642 | pass | deterministic |  |
| case_643 | pass | deterministic |  |
