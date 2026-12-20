# Current status

**2026-12-20 local · LEGION · Build 1182 · Offline bridge and survival checks**

Keep RIFT closed. The simulated crossing now clears the supplied deck and both banks with both capsule sizes. Physical movement stops before the ramp. The previous process, review and combat binding have expired. No defense is active. The last verified movement was the earlier supervised Watch trip described below.

At Sanctum Watch, 18 walking legs and two separate turns ended in verified releases. The recorded path spans 42.3684 XZ units with 39.7524 net displacement. All 68 input handoffs replayed. Of 997 native XYZ samples, 200 show intermediate progress during W holds. Worst arrival error was 0.23201, cross-track error 0.16060 and height residual over the position disk 0.013404 against 0.020327. Modeled horizontal obstacle separation stayed above 0.74013. A 26 ms steering correction shortened to 20 ms on leg 20 left 2.12° error. The next leg needed no correction. A separate 89.66° turn finished 0.062° from target. Desktop input invalidated the next review before key-down. The last confirmed stop was near (7164.192, 871.7715, 3075.891). Reacquire all state before a new run.

Earlier, one mid-hold read saw a changing XYZ and one leg lost fresh defense evidence during settling. Preserve both stops. The native reader now reacquires only a split XYZ sample within three attempts and 20 ms. The owner now services the survival feed during settling. Across 21 **individually completed** walking legs, 1,169 saved Lua samples agreed with all 59 W endpoints to 0.007593 XYZ. 32 interior samples were within 0.007725 of native chords. Only 21 of those host reads completed before key-up. No continuous observation between reviewed stages is implied.

Reproduce both audits offline with the retained LEGION files. The two lists deliberately cover different evidence.

```powershell
$r = 'artifacts/patch-recovery/patch-20261219-01'
$n = "$r/navigation-live-02"
$trip = 'leg05a leg06a leg07a leg08 turn04 leg09 leg10 leg11 leg12 leg13 leg14 leg15 leg16 leg17 leg18a leg19 leg20 leg21 turn05 leg22'.Split(' ')
$ordered = $trip | ForEach-Object { "stage-$_" }
$legs = @('stage-leg01','stage-leg02a','stage-leg03') + @($ordered | Where-Object { $_ -like 'stage-leg*' })
python -B -m scripts.replay_guarded_terrain_course $n @ordered
python -B -m scripts.replay_guarded_lua_trajectory $n @legs
```

**Defense.** The current owner may halt motion and issue a single defensive top-row 4 only within a reviewed foreground window. It requires direct damage from a verified lower-level hostile NPC, a verified motion release or withheld input, the same player, consistent target, learned Sweeping Strike, power and fresh positive combat observations from both Lua and native readers. It never selects, retreats or resumes. The sparse policy can wait for a delayed positive combat transition within the original one-second event budget. The delayed case passed synthetic replay. No verified hostile hit or defensive cast occurred in the completed live windows. Between windows there is no automatic defense.

The owner now stops both motion and defense on lost or contradictory player identity, failed idle checks or an unverifiable motion handoff. It rechecks the approved observation after checking desktop input. A final STOP or movement veto during shutdown blocks success on every guarded stage. In synthetic W and turn replays, a verified release allowed a single 40 ms 4. A missing player, uncertain release, changed selection or operator STOP blocked it. A second incoming event in the outgoing hit frame did not trigger another key.

For a separately authorized future approach, `--post-stage-watch-seconds N` keeps the same owner stationary after a verified turn or walk. It requires `--approach --execute --defend`. The alternative `--post-arrival-watch-seconds N` covers walks only. Both default off and accept 1–24 whole seconds, clipped to the original 30-second review with three seconds reserved for shutdown. Neither renews coverage. Terminal CLI output includes `defenseActive=false`, `automaticResume=false` and a `survival` summary after the sampler joins. Check `playerDeathSignal`, `feedFailure`, last observed health, incoming events and `strikeReleaseVerified`. A signal may be historical. A feed failure cannot establish logout. Null means unknown. An outgoing hit candidate establishes neither a kill nor safety.

**Survival feedback.** The original four-band reader managed 126 consecutive samples. Later the addon strings spread across 11 separate 8 MiB bands. Even the 64 MiB packed reader stopped on a missed sequence. Use `--publisher-ring` with the pinned 1182 session to locate the addon's eight retained publications. Discovery is bounded and can only reject duplicates inside the survey. The first frame is a baseline. Each new report must rotate exactly one slot and retain the other seven. A gap, changed player or lost source ends observation. The read-only LEGION stream delivered 160 reports. Replay verified 161 including the trailing read, all at 18,208 HP with no attacks. Three subsequent Lua samples agreed with a fresh stationary native pose. Combat and death flags remained unknown.

**Current Watch route, offline.** The game closed before Take All. Keep it closed. Discard the old process identity, review and combat binding. Six archived connection screens now veto motion, as do an open Loot panel, desktop intervention, a stale player or STOP. The owner rechecks STOP after the last feed comparison and the native helper watches it through release. A queued attack can reach the defense monitor during static map work. Native reads and movement still require completion or a verified release first. No defensive cast was tested live.

The western bypass now continues south from West 1 before turning around boulder 106. Moving the first two bends to (7164.1, 3072.8) and (7155.6, 3070.7) increases minimum clearance on the seam from 0.56336 to 0.84796. The largest planned turn is 75.45°. The 36-leg approach ends before the ramp at (7221.45, 871.7762, 3050). The remaining 48 legs exist only in the bridge simulation.

```powershell
$r = 'artifacts/patch-recovery/patch-20261219-01'
$a = 'C:/work/RiftWorld/artifacts/post-update-20261219-legion/bridge-assets-01'
python -B -m scripts.waypoint_wide_seam $r --restore
python -B -m scripts.waypoint_watch_checkpoint $r --west-bypass --reacquire --at 7164.19189453125 871.771484375 3075.890625
python -B -m scripts.waypoint_bridge_course $r --from-west --detour --west-bypass --motion-root $a --held-drift --bridge-reserve --west-responses --held-out-responses
```

The first command verifies or restores the separate 560-triangle floor. The second identifies West 1 from the archived stop. The third returns 1 because all ten severe cases stop. Exit 2 indicates missing or rejected evidence. The simulation starts from recorded XZ and bearing with Y at modeled floor tangency. All 12 moderate cases completed 84 walking legs over 218.954 XZ units.

All 105 runs cycling 68 recorded responses completed. A second set replaced forward and short left-turn responses with nine pulses from three earlier legs and kept the other turn groups. All 90 completed. The three comparisons below used the same two response sets and `--stress-banks`. The stricter `--held-drift` command above reproduced every controller result in the middle row. In all four runs the 12 moderate cases finished and all ten severe controls halted in the first two legs.

| Simulation | Total pulses | Worst arrival XZ | Bridge W releases withheld from reentry | Approach legs reversing a turn | Approach legs with four or more turns |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard grade caps | 60,329 | 0.27417 | 863 of 32,077 | 47 | 109 |
| Add `--bridge-reserve` | 61,243 | 0.25245 | 0 of 33,035 | 47 | 109 |
| Also add `--turn-preview` | 61,238 | 0.25434 | 0 of 33,032 | 0 | 20 |

Use the shorter capped steps for the offline crossing. They leave room for an independent position check before the next anchor. With 4,907 shortened W pulses, worst lateral error was 0.22741 and worst height bound 0.017830 against 0.020327. Only 20,137 of 61,243 requests matched an archived key and duration. The 125 and 140 ms ramp limits remain unverified. The optional turn preview uses three aligned approach lanes to adjust a later correction while retaining the current target and both heading checks. Both strategies completed 228 targeted single-leg restarts. The preview used 128 corrective pulses against 113 without it. Keep it optional in simulation.

**Interrupted travel.** For a future authorized session, the route options in `scripts.guarded_terrain_waypoint` are `--approach --next-watch-root $r --west-bypass --watch-reacquire --damp-lane-turn --publisher-ring --local-identity-1182`. These select one newly reviewed turn or walk. A planned turn of 100 ms or more gets its own stage. Before the first key, the Lua and native observations must identify the same checkpoint or lane and agree within 0.02 of the selection. The 0.01 observation disk must fit the 0.30 anchor or lie strictly inside one lane, over 0.31 from either end and within 0.29 laterally. A near-end correction may use the original aim when the refreshed aim alone would allow walking. Every forward pulse must still pass both 4° checks. STOP never clears automatically.

Shortening an eligible approach pulse now leaves a 0.33 reserve before the next anchor. Of 20,475 simulated approach W releases, independent checks matched 6,825 anchors and 13,455 interiors. The remaining 195 reached the bridge stop. Four previously ambiguous cases no longer require a hold. This tests classification after release. A mid-pulse interruption still needs a fresh, unambiguous pose.

The opt-in tests cover 15,552 single-leg approach restarts, including 432 terminal stops, and 6,048 starts near the edges of the seven revised anchors. A separate nominal run of the guarded controller feeds each settled pose into the next decision with the window, zone and input simulated. It took 36 walks and four standalone turns, observed fresh feedback after all 129 pulses and refused the next stage before issuing input.

The simulated bridge has a separate test. Each of 48 legs starts from nine interior positions with four headings and 12 response profiles under the extra vertical drift trial. All 20,736 single-leg runs reached the expected destination, including 432 stops at the far end. No stage needed more than four inputs. All 41,204 W releases passed the swept checks and position review. These interior starts exclude the ambiguous bands near anchors. The physical checkpoint list still ends before the ramp.

```powershell
$env:RR2_TEST_WATCH_REACQUIRE = '1'
python -B -m unittest tests.test_waypoint_watch_reacquire_retained
Remove-Item Env:RR2_TEST_WATCH_REACQUIRE
```

**Bridge contact in simulation.** The old single bend missed the required clearance at animated placement 368. Two bends through (7231.45, 3053.72) and (7240.45, 3050.42) clear all seven modeled render tracks. Without a ground response, the stressed deck still fails on all three strips by up to 0.01624 on the centerline. Keep that control with `--tangent-gap-y 0` alone in place of the bank and reserve options.

Before observation error, the simulator lifts low proposals only as far as needed to clear both lower spheres. It accounts for edges and changes of slope across each triangle. The pointwise check covers all three padded rectangles. Continuous sweeps check the steps separately, retaining the original feedback samples. The bank-and-reserve case verified 35,027 bridge W steps in 117,598 segments. Straight interpolation alone left 3,341 steps unresolved. The floor response inserted 47,544 internal knots with up to 0.004716 extra lift between samples.

`--finite-deck` uses the 76 deck faces. `--stress-banks` adds the 44 visible bank faces, with 1,073 supporting planes in total. `--held-drift` adds four binary32 Y steps (0.000244140625) of independent error after contact, above the largest observed West shortfall. It preserves the original 0.01 XZ and 0.020327 Y proposal errors and separately includes root rounding. Maximum modeled correction is 0.019363 and the remaining modeled obstacle gap is at least 0.53307 against 0.30. No saved foot position is adjusted.

```powershell
python -B -m scripts.waypoint_deck_observations $r
python -B -m scripts.waypoint_bridge_floor_trial $r --motion-root $a --held-drift --out "$r/bridge-variant/new-held-drift.json"
```

Use a fresh output filename. On LEGION, RiftWorld verified the version 4 export `deck-held-drift-01.json` on nine lines across 720 segments. The 0.25 and 0.50 capsules cleared all 2,367,360 segment, face and capsule combinations, including 854 terrain and 714 other obstacle faces. The same stress on the old bank lines left 1,360 pairs unresolved. The 0.050001 terrain shell is a sensitivity test. Physical response and unmodeled extents remain open. See the pinned command and input digest in the RiftWorld README.

The additional height allowance fits all 283 unchanged in-strip readings and 268 assumed straight chords. The smallest remaining height difference above the required minimum is 0.0000642 inside a chord. With the original XZ error and rounding, the archived chords tolerate an additional downward shift of 0.000867 for the planner and 0.001582 for the player. Applying the entire 0.020327 after the fact leaves every chord unresolved.

An independent full-mesh check on the original chords plus one isolated reading cleared 884,472 pairs with rounding and the extra drift. The last in-strip reading is about 19 XZ units short of the exit. All 48 archived exit readings were outside the proposed lane. One halted return chord admits a 0.000554 planner-shell overlap there under an allowed horizontal shift. The archive cannot establish a physical impact or qualify the crossing.

Across 311 objects represented only by a point, the tightest additional radius on the approach must be below 1.289 at falling-leaves placement 183, up from 0.163. The calculation includes a 0.50 planner radius, 0.01 read allowance, at least 0.100001 obstacle shell and 0.30 margin. After checking the seven motion tracks separately on the bridge, 304 points remain. The three strips require additional radii below 3.603, 11.479 and 5.905 respectively. These are conditional limits. Object sizes and physical contact response are still unknown.

A stationary sample supports a 0.25 radius and 2.20 height. Five of 223 distinct held West positions fell below modeled contact by up to 0.000213. Four remain below even with favorable float rounding. All 167 settling and 18 settled positions cleared it. The first useful new joint comparison is seam goal 3 at overall stop 4 near (7158.433, 871.9405, 3071.4). Its nominal root is 0.433 from the nearest edge of face 333 on a 4.53° slope. The two terrain exports share a source. Use `scripts.waypoint_player_support_1182 $r --west-bypass --sample-dir $joint --sample-sha256 $jointPin` only with a matching new capture.

**Earlier controls.** The original 32-leg approach used a 0.387911 limiting modeled clearance. The 80-leg direct course completed 12 moderate runs using planner heights. With `--from-west --tangent-gap-y 0`, two stopped at the old Seam 4. The constant starting gap of 0.00471960607 removed those stops in simulation. It has no demonstrated validity on the ramp. Recheck the original contact records with `scripts.waypoint_west_contact_observations $r` and `scripts.waypoint_player_support_1182 $r`.

**Earlier bridge comparison.** `python -B -m scripts.waypoint_bridge_corridor $r` builds a 406-point, 276.93-unit static guide. All 405 supplied chords cleared the independent collision check. All 56 terrain-following simulations arrived but failed the modeled deck shell separation, with possible penetration up to 0.017042. Changing guide Y alone left every simulated control input unchanged. `python -B -m scripts.waypoint_bridge_support_cut $r` returns 1 for a geometric conflict. At X 7246 and 7326, the represented floor offers no lateral bypass under the same uncertainty. Keep the historical fence, 0.30 obstacle margin and STOP. RiftWorld `faaa90e` also fixes two false clearances involving tied floor and wall contacts and a capsule inside a closed solid.

**2026-12-20 local · LEGION · Supervised turning, ground feedback and combat interruptions**

Build 1182 at Sanctum Watch recorded nine A/D pulses on four independently reviewed headings. All released. The final heading errors were 1.85°, 0.42°, 0.94° and 1.80°. The last correction crossed −180° to +179.45° and ended at +157.80°. Each turn had separate pose reads and a settled check with no detected translation. The retained `navigation-live-02/turn-replay` files include the visual comparisons. These are body-facing candidates.

Eleven downhill W pulses crossed a 10-unit lane in stages. All 215 position observations, including 48 held intermediate reads, passed the terrain disk comparison. The maximum residual bound was 0.011756 against 0.020327. The first settling sample differed from the endpoint by up to 0.09168 in XZ. The 7.5-unit leg stopped after release because a 0.112-unit forward overshoot looked like reversal. The new check tests signed travel as well as distance and retains the approach and arrival limits. The stop remains in the evidence. A freshly reviewed final leg ended 0.113 from station 10. Local grade replay lives in `artifacts/patch-recovery/patch-20261219-01/historical-support/grade-01.json` with SHA-256 `2D2D234DAFCF7E316D867F2BF8902136F7ED04D503828D8DFE80775679C3490A`.

The operator had to fight hostiles between experiments. Full health at individual reads missed those encounters. The prior pose and route were discarded. On LEGION only `RiftReader2Casting/survival.lua` was backed up and replaced. The approved out-of-combat reloads advanced the separate telemetry epoch from 23 to 24, then 25 after correcting sparse flag handling. The NPC survey and other addon files were unchanged. A new RR2SURV1 binding reported the correct player, 18,208 HP, power 100, and learned Sweeping Strike at cost 22. Combat and death booleans and idle cooldown fields can be absent. Preserve those unknowns. One read scope missed generations in an adjacent band. Bounded adjacent coverage then supported 226 consecutive observations over 47 s. The first combined window logged 56 observations including one trailing read, 15 warm idle checks (median 14.36 ms) and no attacks. No claim of live defense follows from this window.

For the bridge, a historical 78.8 ms chord at the 409/496 seam entered the modeled 0.050001 deck shell by 0.000161 while both endpoints cleared it. A fixed upward correction fails withheld-height tests. Keep the shell and 0.30 obstacle requirement. The pinned western guide is fenced after zero-based goal 116 under the six-unit modeled reach bound. The first refused goal is 117. This conservative fence covers 28 simulated outbound traces. It grants no physical arrival or crossing authority. See `scripts/waypoint_bridge_transition.py` and `scripts/waypoint_bridge_fence.py`.

**2026-12-19 · LEGION · Feedback-driven direction changes at Sanctum Watch**

Build 1182 completed a supervised two-axis trip and return. The existing local Waypoints controller chose a single translation at a time, reread the settled pose, and then chose a different key. There was no turn, camera input or route playback. The character kept a bearing of −38.49884°. The first review stopped before dispatch because the experiment had reversed the Q/E signs in its allowed directions. The measured basis gives Q at +90° and E at −90° relative to forward. After correcting the experiment and reviewing fresh state, the two legs passed.

| Leg | Starting distance | First action | Remaining distance | Second action | Final XZ error |
|---|---:|---|---:|---|---:|
| mixed-02 | 0.59666 | Q 76 ms | 0.38180 | S 125 ms | 0.04237 |
| mixed-03 | 0.58342 | E 76 ms | 0.38575 | W 64 ms | 0.11985 |

The last observed XYZ was (7126.361, 870.59247, 3088.2207). The character returned within 0.30 of the original XZ. Two settled pose checks found zero drift. The independent window and player inspection at 23:11 PHT found no held inputs and three stationary samples. No input task remains running. Reacquire the current client and publisher before another trial.

**Session totals, including the earlier trials below.** All 13 pulses released. Eleven traced pulses recorded 39 held intermediate positions and 128 settling samples. All 211 native observations including endpoints met the terrain comparison. The worst modeled disk bound was 0.011702 against the historical 0.020327 comparison. Three pulses also had separate Lua brackets with 76 checked observations. Only twin-01 includes both intermediate native and Lua measurements. The five completed Waypoints legs replayed against their saved facing sources and numerical calibration. The earlier single-step return and seam stop are separate experiments. Focused validation passed 189 .NET tests and 190 Python tests with one historical skip. RiftWorld passed 345 tests.

The reviewed area extended 1.10 units in each direction along and across the original heading. The nearest represented obstacle bound exceeded 10.42 units and modeled floor separation exceeded 0.02394. This only covers the local area. Local sources under `artifacts/patch-recovery/patch-20261219-01` include `livecheck-archive-02/local-square.json` (SHA-256 D4A6BB1F04B22ED54202C1501C03DDC736B297F4D90348F0CA9C2B84FC26F54F) and `feedback-live-01/all-translations.json` (464150597E586A670159BE61F6358CF265E90E70946EF9C416232F0D7F22F3D9). The measured helper was selected for these trial processes only. The local review harness, native captures and game assets are untracked.

**Next.** Test bounded heading changes with fresh independent pose evidence before combining them with translation. Keep modeled Watch, bridge and Plaza playback stopped pending actual bridge support and collision validation. No reduction to the 0.30 clearance requirement.

**2026-12-19 · LEGION · Live feedback during movement and three supervised Waypoints arrivals**

At Sanctum Watch on build 1182, the local controller selected every pulse for each of the three goals below. After each release it read a fresh player pose and calculated the remaining distance. Each leg had its own visual review, exclusive reservation, F8 STOP and input budget. The test was confined to a surveyed straight strip at the original bearing of −38.49884°. The controller used a 0.30 arrival radius with a 0.010 horizontal error allowance and a further 0.020 approach reserve.

| Saved leg | Initial XZ distance | First pulse and remaining distance | Final pulse | Settled XZ error |
|---|---:|---|---|---:|
| leg-03 | 1.51353 | W 150 ms, 0.58602 | W 99 ms | 0.04967 |
| leg-04 | 0.90966 | S 150 ms, 0.44503 | S 146 ms | 0.01695 |
| leg-05 | 0.43690 | W 74 ms, arrived | No further input | 0.04183 |

Each leg confirmed arrival and two further pose samples had zero drift. The final measured XZ was (7126.45215, 3088.22485). A subsequent independent readiness check found the foreground client stationary with no held inputs. Reacquire the start before any new action. No route or checkpoint was activated.

**What was measured.** Nine released pulses include the two earlier endpoint experiments below. Seven also recorded native XYZ during movement using the isolated 1599df2 helper, with a single native lease and an observer separate from key release. The trace checker verified 29 distinct intermediate observations during key holds and 83 settling observations. No XZ drift appeared between the first settling read and the settled endpoint. All 141 native observations including endpoints fit the local terrain with maximum disk bound 0.011702. These observations do not bound the distance traveled immediately after release.

The first traced leg stopped after one released S pulse. A sample at Z 3087.9978 put the 0.010 disk on both sides of a seam. Commit 63f4a80 bounds both slope-adjusted planes across that disk after verifying the shared XYZ edge and excluding competing support. The original trace then passed. Subsequent movement started with a new review. The position error allowance did not change.

In twin-01, seven held native readings and two intermediate Lua frames recorded the same backward move. The 26 Lua observations and 25 helper observations met the height bound. Maximum sample-to-chord discrepancies were 0.004993 XZ and 0.004109 Y across both directions. The nearest raw native reads to Lua sequences 9935 and 9936 were 0.023803 and 0.003805 XZ away. The comparison uses modeled segments between observations, with independent clocks and no assertion of simultaneous samples.

From the LEGION RR2 root, replay the saved joint observation or a measured leg pulse.

```powershell
$py = '.local/physical-python-link/core/Scripts/python.exe'
$r = 'artifacts/patch-recovery/patch-20261219-01'
$d = "$r/feedback-live-01"
$p = "$d/twin-01"
$floor = "$r/livecheck-position-01/terrain-6912-3072.obj"
$sha = '9A65B39F40C886AF3DEEF73C63AA68504D43F88FC8275777C0D2AE731E6D19DD'
& $py -B scripts/replay_physical_motion_feedback.py "$p/zone/summary.json" "$p/before.json" --after "$p/after.json" --pulse "$p/pulse.json" --floor $floor --mesh-sha256 $sha --trace-xyz
& $py -B scripts/physical_motion_terrain.py $floor --mesh-sha256 $sha --pulse "$d/leg-03/pulse-2.json" --trace-xyz
& $py -B scripts/physical_pulse_response.py --pulse "$d/leg-03/pulse-1.json" -38.49884 --pulse "$d/leg-03/pulse-2.json" -38.49884
```

Local evidence under `$d` includes `all-responses.json` (SHA-256 4917405DC020B5A6043D154770AC69A273C65CC8A0F1A5A3FBD30DF3EB12509E) and `twin-01/combined-trace.json` (C92DA77F7ED5B8133529F8494D465FE77E8EC89FD6B56C2A4683138C5CC7A236). Each completed leg has the decision events, facing sources, helper receipts, result and settled poses. The isolated build is under `artifacts/tools/physical/20261219-1182-trace-01/native-reader`. The default installation and calibration remain unchanged. Host-specific experiment runners and local captures stay outside Git.

The later direction-change trial above covers local translation along both axes. Keep the modeled route stopped. The straight strip does not validate general obstacle avoidance, bridge contact, combat handling or unattended travel.

**2026-12-19 · LEGION · Supervised Silverwood movement feedback on build 1182**

After a logout the same process and window remained present. The player key disappeared while the window was minimized. Use the read-only motion readiness command below to inspect both states together. A missing key can also mean loading. After login, reacquire the player, window, input state and advancing publisher even if the PID is unchanged.

The first measured experiment returned to the starting area in two separately reviewed steps. The outward S sample requested 210 ms. The local waypoint controller chose W for 111 ms from the new observation to the original measured XYZ. The controller reported arrival after a second released observation, with final XZ error **0.075120**. Each helper confirmed release. A separate readiness check found no held desktop input and three equal positions. This establishes changed endpoints on this short segment only.

| Retained step | Native distance XZ | Lua distance XZ | Maximum horizontal disagreement | Intermediate Lua samples | Maximum modeled height error including 0.010 XZ disk |
|---|---:|---:|---:|---:|---:|
| out-03 | 0.652214 | 0.648099 | 0.003581 | 2 | 0.011070 |
| return-01 | 0.727334 | 0.726398 | 0.003581 | 1 | 0.010222 |

The 50 checked Lua frames include one on the shared terrain edge between faces 10485 and 10506. Both sides fit the historical 0.020327 height comparison. There are gaps between frames. The clocks are independent. Neither movement step has native intermediate samples. The stationary control did not pass the changed-state check. A simultaneous native position burst conflicted with the helper lease and sent no input. Preserve that lease and use separate native bursts bracketing the Telemetry scans.

From the RR2 root on LEGION, substitute a freshly selected PID for the readiness check. The second command replays only saved local files. Repeat with return-01.

```powershell
$py = '.local/physical-python-link/core/Scripts/python.exe'
$r = 'artifacts/patch-recovery/patch-20261219-01'
& $py -B scripts/physical_motion_readiness.py --expected-host LEGION --physical-pid $selectedPID
$p = "$r/feedback-live-01/out-03"
& $py -B scripts/replay_physical_motion_feedback.py "$p/zone/summary.json" "$p/before.json" --after "$p/after.json" --pulse "$p/pulse.json" --floor "$r/livecheck-position-01/terrain-6912-3072.obj" --mesh-sha256 9A65B39F40C886AF3DEEF73C63AA68504D43F88FC8275777C0D2AE731E6D19DD
```

RiftWorld 3803851 recovered source bounds for the 14 spheres and the chair's cylinder and rotated box. The 56 simulated trips retained distinct obstacle clearance above 0.78999 with modeled scaled margins. A separate bridge test in 7432c8f found a possible 0.012317 overlap at placement 384, body 31472, face 283 under combined uncertainty if the serialized 0.05 margin acts as an outward support shell. This is a sensitivity test. Actual collision filters, support contact, and empty or missing components remain unverified. Keep the 0.30 obstacle requirement and STOP on modeled routes. Do not infer bridge or Plaza acceptance from local movement.

The local archive folder is `$r/livecheck-archive-02`. Sources include typed-residual-bounds.json (SHA-256 6EC2518B7474F5234A868229EF695C0A2B15565C7F873FB200643E13FF44B432), bridge-shell-final-full.json (C566DFC9B5AED82942E1B8B3D95712FA4D34346DAB04AEBBCBC323F9DA5DBC47) and local-out.json (9E3E1E320AD69467296D78248C7B2FA0464720FE4C038B6AAD821B3585530068).

**2026-12-19 · LEGION · Western approach to Watch, bridge and Plaza**

The build 1182 position pair at 22:15:37 and 22:15:41 PHT replayed at (7126.477, 870.6081, 3088.1912). The single-face check on face 10506 gives Y residual +0.008713 and a worst absolute residual of 0.0092772 over a 0.010 XZ disk. This is within the conservative historical 0.020327 comparison. It does not measure horizontal accuracy. Three actor samples through 22:28:38 matched the position and player on the same client. Zone candidate `z0000000CB7B53FD7` matches the archived Silverwood mapping. Stationary cached observations cannot establish freshness under movement. No game input or focus change.

RiftWorld `8bd1e21` resolved the CDR tag issue below. Both western tiles yielded 342 source placements with 273 HKX associations across 61 distinct assets. 67 components were empty and two absent. Of 527 bodies, 415 meshes and 97 cylinder cores are represented. 14 spheres and one compound shape have provisional bounds only. The serialized margin and the engine's collision filters remain unqualified.

The two earlier western guides fail at boulder 105 (tile 6912/2816, body offset 192). Across the same 5,983 regional obstacle triangles, 143 and 109 pairs were unresolved. Via (7158, 3052), the new 122-point guide has zero unresolved pairs. All 56 terrain-feedback runs reached all 6,832 goals under simultaneous 0.010 radial XZ and 0.020327 Y uncertainty. Minimum floor separation was 0.030680, distinct obstacle separation at least 0.889999 and core separation 2.41563. Worst final XZ error was 0.26940. These are bounds on represented surfaces in simulation only.

The offline join uses the exact XYZ of waypoint 92 after applying the east detour. Index 93 repeats that position intentionally. The complete route has 280 points to Plaza and 214 toward Watch with `--toward-start`. Playback and resume refuse explicitly stopped or offline evidence. Keep STOP and the 0.30 margin.

All 56 continuous simulated Plaza trips passed, 28 in each direction, with one controller per trip. All 15,680 goals completed in 26,851 simulated pulses. Worst junction XZ error was 0.101503 and worst final XZ error was 0.277797. Across the reconstructed traces, minimum support separation was 0.030887, distinct obstacle separation exceeded 0.88999 and core separation exceeded 2.41563. Coverage is limited to supplied geometry. There was no live traversal.

From the RR2 root on LEGION, the first command uses local receipts. The second uses only tracked fixtures.

```powershell
$py = '.local/physical-python-link/core/Scripts/python.exe'
$o = 'artifacts/patch-recovery/patch-20261219-01'
& $py -B scripts/physical_position_terrain.py "$o/livecheck-position-02/manual-motion.json" "$o/livecheck-position-01/terrain-6912-3072.obj" --mesh-sha256 9A65B39F40C886AF3DEEF73C63AA68504D43F88FC8275777C0D2AE731E6D19DD
& $py -B scripts/waypoint_corridor.py tests/fixtures/watch_bridge_plaza.json --detour tests/fixtures/watch_east_detour.json --approach tests/fixtures/watch_west_approach.json --join-at 92
```

Local evidence under `$o/livecheck-connect-02/` includes `western-distinct.json`, `west-bypass-watch-92.json` (SHA-256 `7BC73E3021D37EFBBBEBE24B066798C991CD0F1CE03EF7168AE14DC14F71F3CE`) and `west-plaza-model.json` (SHA-256 `B9519BB77FC2CE0F65F8A0728080D2ED09972469A2E66B1F4F97E7E8A2460ED1`). The linked `west-plaza-replay.json` and `west-plaza-clearance.json` have SHA-256 `828E8E6A161B1CABB632ED2C520660ABD45B84875C47AF3534B189CBCEE23F55` and `493CCDFDF6FF1A828A3D1424F39AB076F86FB595F4BF518479B7BEE4ED81EED2`. These local checks use terrain feedback. The portable controller tests interpolate guide heights and only test arrival behavior.

**Next** — Check changed-state position freshness with a new manual movement pair and independent feedback, and verify the remaining shape and margin assumptions before considering supervised traversal. Reacquire and recheck the start if the player moves. Never transfer a prior client's identity or the modeled start to live playback.

**2026-12-19 · LEGION · Live position handoff, 21:54–21:55 PHT**

Continue from `codex/rr2-local-feedback-20261128`, code baseline `4664755`. One RIFT client was running on LEGION, build 1182, PID 28844, start UTC ticks 639332836167806083, HWND 1835894. These identify the capture only. Recheck the current client before another read. No focus change or game input occurred. No route was activated.

The two native samples at 21:54:20 and 21:54:23 both gave **(7126.477, 870.6081, 3088.1912)**. All three actor-pose samples through 21:55:23 had matching before/after position brackets and player identity. The zone candidate `z0000000CB7B53FD7` matches archived build 1182 Silverwood telemetry. These are cached native candidates. Identical readings establish repeatability only. The actor Y of 870.5481 already subtracts the 0.060 offset and is not an independent terrain measurement.

**Terrain comparison.** The current asset manifest supplied `world_terrain_6912_3072.nif`. Face 10506 (zero-based) slopes 3.228401° and gives floor Y 870.538592. With the 0.060 offset and radius 0.50 slope correction, predicted Y is 870.599387. Observed minus predicted is **+0.008713**. This exceeds the previous seven build 1182 samples' maximum absolute error (0.003383) but fits the 663-position historical envelope (~0.020326). A stationary sample cannot establish XZ accuracy or moving performance.

**Offline approach.** At Z 3072 the two terrain tiles match exactly near the crossing. Across the whole seam 125 of 129 nodes match exactly and the largest difference is 0.0001221. The 28-point connection to (7134.956, 871.77313, 3066.645) passed 56/56 terrain-only simulations in both directions with 0.010 radial XZ and 0.020326 Y uncertainty. All 1,568 goals completed. Worst final XZ error was 0.273094, maximum slope 11.3631° and no jumps were required.

**Navigation stays blocked here.** The nearest waypoint on the 251-point eastern route is index 92, 101.61075 units away in XZ. The old western start is 23.15453 units away. Never skip the intervening gap or reuse the old start. No verified obstacle or cylinder clearance extends from this position to the route.

**Next step.** Recover structure placements for both western tiles offline. The local `world_6912_3072.cdr` matches the archive, but the placement reader stopped at wire type 0. Verify the records and HKX transforms against source bodies, then sweep the full approach with the combined errors above and the 0.30 obstacle margin. Keep STOP until the missing coverage is resolved and motion is separately qualified.

Evidence under `artifacts/patch-recovery/patch-20261219-01/` stays local. From the LEGION repo root, replay the pair and the terrain prediction offline. The local OBJ omits only the scene's unsupported group declaration.

```powershell
$root = 'artifacts/patch-recovery/patch-20261219-01'
$py = '.local/physical-python-link/core/Scripts/python.exe'
@'
from pathlib import Path
import sys
from scripts.physical_manual_motion_probe import replay
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_surface_profile import floor_sampler
p = Path(sys.argv[1]) / 'livecheck-position-01'
m = replay(p / 'manual-motion.json')
assert m['beforeXYZ'] == m['afterXYZ'] and m['verification'] == 'source-replayed'
x, y, z = [m['beforeXYZ'][axis] for axis in 'xyz']
mesh, _ = read_mesh(p / 'terrain-6912-3072.obj', '9A65B39F40C886AF3DEEF73C63AA68504D43F88FC8275777C0D2AE731E6D19DD')
predicted = floor_sampler(mesh, offset=.060, slope_adjusted=True)(x, z)
print(y, predicted, y - predicted)
'@ | & $py -B - $root
```

The pair replay verified both source hashes. `livecheck-position-01/session-proof.json` (SHA-256 `01E2AA8F67CD8FE01B03F647878434F3BA80DAD762E4AA0C06C6F0C207E5B45B`) records the original coverage gap and hashes for the actor, zone and archive evidence. See `livecheck-terrain-01/independent-check.json`, `livecheck-terrain-01/seam-check.json` and `livecheck-connect-01/west-anchor-01.json` (SHA-256 `ABAE4BCF0D740BD0756EB0CB17C2C868F828CC9D71ECCD355FC1E02DB809E328`) for the new terrain checks. Leave the unrelated working change in `tests/test_physical_manual_motion_probe.py` alone.

**2026-12-19 — LEGION terrain feedback and recovery on the 251-point eastern route. Offline evidence only.**

Waypoint 45 moved 0.030 in Z. The route now spans 218.34532 units with the original endpoints. Keep the 0.30 obstacle requirement. The shorter route still fails at buried face 218.

Use `floor_sampler(faces, offset=.060, slope_adjusted=True)` to set the initial simulated Y and update it at each forward pulse. Choose the upper support at the simulated XZ, then apply the slope correction. Keep target heights fixed. For clearance, reconstruct support crossings with `profile` on the entire trace. Joining sampled heights with straight lines produced spurious floor penetrations and sub-margin sweeps on the tested tracks. `terrain_replay` in the corridor tests exposes both the samples and the continuous reconstruction.

| Test on the current route | Outcome |
|---|---|
| 56 ordinary, 56 full-error and 128 held-out replays | 240/240 arrivals in each height model. All 60,240 goals, 4,320 intermediate confirmations and 290,603 observations per model. XZ tracks, timing and pulses matched. |
| Independent slope-adjusted sweep across 105,683 triangles and 98 cylinder cores | Minimum distinct obstacle 0.302740, support 0.013788, cylinder 0.412178 under 0.010 radial XZ plus 0.020326 absolute Y uncertainty. |
| Interpolated waypoint heights | Minimum obstacle 0.300557. The 119 tracks with possible floor penetration rule out using this interpolation for collision decisions. |
| Interrupted replay with the original heading logic | Reverse fast-7 arrived but missed the overhead margin at placement 350, body 192, face 30. Clearance 0.273435. Moving waypoint 47 reduced clearance on other profiles. |

All 56 full-error interrupted trips passed with bounded recovery. Each trip had eight explicit stops. All 448 attempts to move while STOP was set were blocked. After release and explicit resume, 224 completed goals continued at the next goal. The remaining 224 interruptions retried the unfinished goal. All 14,056 arrivals and 972 intermediate confirmations passed. The minimum distinct obstacle clearance across the 56 recoveries was 0.307078. Reverse fast-7 now has 0.318021. The 448 checkpoint hashes and all trajectory samples matched the independent diagnostic. See `joint-resume-01/manifest-implemented.json` and `compare-implemented.json` under the local evidence root.

Bounded recovery uses `play_route(..., runner=run_route, height_aware=True, face_waypoints=True, arrival_bounds=ArrivalBounds.independent_reads(horizontal_error=.01, height_error=.020326))`. With these bounds, explicit resume targets 3.5 degrees throughout the resumed trip, including before new drift evidence arrives. A correction must improve alignment. Keep the four-degree stop guard, stationary confirmation and latched STOP. Checkpoints now revalidate the original endpoint and require consistent release evidence before advancing. A repeated indexed guide cannot consume a coincident successor.

Run `python -B -m unittest tests.test_corridor_resume tests.test_waypoint_playback tests.test_waypoint_terrain_clearance` for portable checks. On LEGION, review a saved recovery track from the repository root with the following command.

```powershell
$root = 'artifacts/patch-recovery/patch-20261219-01'
$east = "$root/connect-watch-01/east-185-01"
$py = '.local/physical-python-link/core/Scripts/python.exe'
& $py -B scripts/waypoint_terrain_clearance.py "$root/joint-resume-01/traces-implemented.json" `
  --case fast-7 --goals 251 --offset .060 --horizontal-error .010 --height-error .020326 `
  --floor "$east/corridor-floor-union.obj" `
  --mesh-sha256 2B32DD00B7BAF389A308B63FB4D3B440B947623F6690D934D3BDAF190B99164C `
  --obstacles "$east/obstacles-union.obj" `
  --obstacle-sha256 74914632D55C91F302FAC4FF11BA312AAB43B1EF3A5E6A55CE21B8188C6397AA `
  --terrain "$root/connect-alignment-01/corridor-terrain.obj" `
  --terrain-sha256 35C2AF9B3688D183684B1CA036F7D8ADE1268CFCAE54160790D84B70FB34565C
```

For the negative control use `traces-m45.json` in the same directory. Exit 1 means clearance is unresolved and 2 means invalid inputs. Exit 0 covers the supplied surfaces only. No output grants movement authority.

Local archive evidence under `artifacts/patch-recovery/patch-20261219-01/joint-archive-01` includes `m45-240-both.json`, `profile-e476103-summary.json` and `disk-resumetrim.json`. The 0.060 offset, slope response and uncertainty budgets remain simulation assumptions. The current client still lacks measured contact behavior on the steepest surfaces and deck transitions.

**Earlier 251-point baseline before the waypoint 45 adjustment and checkpoint corrections.**

Use `ArrivalBounds.independent_reads(horizontal_error=.010, height_error=.020326)` with `run_route` and known waypoint heights for this offline test. The 0.010 bound is the radius of a disk in XZ. Height error is independent. Neither value is a measured worst-case bound for the current client.

Two stationary observations can differ by twice the horizontal error. The first observation must be within 0.270, leaving 0.020 for that disagreement. Confirmation after release must be within 0.290. Both readings still fit the 0.300 true-radius requirement. Both height checks reserve 0.020326 from the 0.5 goal or 1.0 intermediate limit. A 0.002 approach reserve stopped 33 of 56 full-error runs on the earlier route. Default callers keep the existing behavior.

The eastern route now covers 218.32181 units. Only modeled points 43–46 changed in this revision. The planned detour clears 0.320386 from distinct obstacles under the combined bounds. The shorter route stays rejected at 0.184174 against buried face 218. Use the same pinned meshes as below.

| Final controller replay | Complete trips | Minimum slope-adjusted obstacle clearance | Minimum support separation |
|---|---:|---:|---:|
| Ordinary feedback across seven response profiles | 56/56 | 0.303389 | 0.013680 |
| Full 0.010 radial XZ and signed 0.020326 Y error at each read | 56/56 | 0.302740 | 0.014493 |

Four headings in both directions produced 28,112 waypoint arrivals and 2,016 intermediate arrivals across 135,865 observations. Independent checks used 105,683 archived triangles and 98 cylinder cores. A separate 128/128 arrival-only check on eight held-out seeds for noisy and combined response profiles passed. Those extra tracks have no archive clearance claim. The widened support check found no gaps or jumps on 34,827 replay segments. The swept capsule uses an independent error disk and height interval along each trace. The minimum cylinder bound was 0.412178. Steep terrain came within 0.103912. The 0.30 margin applies to distinct obstacles.

**Height remains a blocker.** Interpolated guide heights produced 55 tracks with possible floor penetration (up to 0.01519) and one ordinary slow run with just 0.298072 obstacle clearance. The passing reconstruction uses `profile(..., offset=.060, slope_adjusted=True)`, adding `0.5 × (sec(slope) − 1)` and taking the higher requirement at each shared vertex. It preserves raw residuals and rejects floor steps. It does not repair failed supplied heights in the selector. The full archive checks use modeled heights. Recomputing floor height as XZ changes was checked separately at the tightest segments. A full proof across all floor transitions and current-build evidence for steep slopes and bridge contact are still needed.

Run the portable 56-case regression from the repository root with `python -B -m unittest tests.test_waypoint_corridor.CorridorTests.test_full_radial_and_signed_height_error_on_every_observation`. For the planned paths on LEGION, run the selector command below with `--horizontal-error .010 --height-error .020326` appended. The separate sweep option `--tracking-error` adds an isotropic 3D radius. Do not apply it again for the same XZ error.

Local evidence under `artifacts/patch-recovery/patch-20261219-01` includes the following.

- `joint-arrival-01/tracked-xy-03` and `tracked-ordinary-03` pin the final controller traces. `tracked-holdout-03/manifest.json` records the extra arrival tests. `portable-match.json` confirms all 56 full-error tracks match the repository replay.
- `joint-archive-01/selected-112.json` pins both archive checks and raw witnesses (SHA-256 `4DF812ED65DCC092CFAD53076EF30A35294AF59419B24B35CA2812737DA0F800`).
- `joint-support-01/three-xy-01-proof.json` and `three-ordinary-01-proof.json` check support continuity. `joint-bend-01/revision-joint3.json` pins the 73-point replacement section.

**Earlier LEGION baseline before combined errors and the revised bend (2026-12-19).**

The 209-point route still fails the 0.30 obstacle margin at buried Watch face 218 (about 0.2045). Placement 223, body 192, face 218 maps to composite triangle 101, Watch obstacle 58 and union obstacle 80 by exact XYZ. Its minimum depth below terrain is 0.14944.

The 251-point route replaces only the modeled Watch bypass, preserves every recorded leg and covers 218.27979 units. It widens the pillar turn at point 16, avoids clipping the east edge at 46 and keeps reverse tracks off the steep triangle at 49. No burial exemption is needed. The raw obstacle report retains duplicated floor hits. Only verified connected supports are separated for the distinct-obstacle check.

From the RR2 root on LEGION, compare both original-height paths on the same local meshes. The selector requires continuous support, terrain clearance and the full distinct-obstacle margin. It returns the shortest qualifying candidate for simulation or exits 1 if neither qualifies. It does not evaluate controller traces or cylinders. Keep `STOP=true`.

```powershell
$root = 'artifacts/patch-recovery/patch-20261219-01'
$east = "$root/connect-watch-01/east-185-01"
$py = '.local/physical-python-link/core/Scripts/python.exe'
& $py -B scripts/waypoint_corridor.py tests/fixtures/watch_bridge_plaza.json `
  --detour tests/fixtures/watch_east_detour.json --select-strict `
  --floor "$east/corridor-floor-union.obj" `
  --mesh-sha256 2B32DD00B7BAF389A308B63FB4D3B440B947623F6690D934D3BDAF190B99164C `
  --obstacles "$east/obstacles-union.obj" `
  --obstacle-sha256 74914632D55C91F302FAC4FF11BA312AAB43B1EF3A5E6A55CE21B8188C6397AA `
  --terrain "$root/connect-alignment-01/corridor-terrain.obj" `
  --terrain-sha256 35C2AF9B3688D183684B1CA036F7D8ADE1268CFCAE54160790D84B70FB34565C
```

| Independent offline checks | Result |
|---|---|
| Planned detour on 2,150 floor, 741 obstacle and 1,949 terrain triangles | Zero height jumps. Distinct-obstacle lower bound 0.33788 at supplied heights, 0.33100 after floor projection with offset 0.060. |
| 105,683 archived triangles and 98 cylinders, both directions, four headings, nominal and faster response | 16/16 runs and 4,016/4,016 goals. Worst final XZ error 0.09035 or less. Minimum distinct-obstacle clearance 0.32549 at simulated heights and 0.32778 with slope-adjusted heights. Minimum cylinder clearance 0.42695. |
| Seven response profiles on the smaller Watch export | 55/56 finished. All completed tracks cleared 0.30 with 0.01 tracking allowance, worst raw bound 0.30092. One noisy arrival at junction 6 correctly stopped on confirmation at 0.30145. Preserve the 0.30 guard. |

Portable replay uses `python -B -m unittest tests.test_waypoint_corridor tests.test_waypoint_terrain_clearance`. Local evidence under the root above includes `connect-independent-01/east-185-bend4-46-all.json`, `stress-east-251-01/bend-49-and-46-geometry.json`, `stress-east-251-01/settle-point-6.json` and `connect-watch-01/east-185-01/east-bend46-uncertainty-01/summary.json`.

**Execution stays disabled.** The 0.30 margin applies to distinct obstacles. Steep terrain came within 0.12672 in a faster run. With XZ fixed and slope-adjusted height varied by the historical 0.020326 error, eight nominal tracks retained 0.30787 Watch obstacle clearance. This is a sensitivity test. Build 1182 height observations reach only 8.21° versus 27.77° on this trip. Horizontal alignment, steep-slope contact, bridge behavior and missing bodies remain unverified. Next, test coupled horizontal and height error against the archived faces before considering live qualification.

**Earlier 209-point baseline on LEGION, before the eastern detour (2026-12-19).**

The 209-point corridor starts on Watch at (7216.670, 872.778, 3028.481) and ends in the plaza at (7377.956, 871.776, 3069.373). It covers 190.824 source units in 3D. The separate western approach below is outside this trip. All ten sections share exact XYZ junctions. They combine historical observations and modeled replacements across time gaps.

| Crossing | How it was connected |
|---|---|
| Watch to approach | Turn wider around the pillar, bypass cylinder 426 and rejoin the approach at observed point 6. The original recorded start overlaps the modeled cylinder. |
| Approach to bridge | Follow 24 deck vertices over the 76.70-unit XZ gap on placement 384. Interpolating endpoint heights alone went 1.947 units below the deck. |
| Bridge to plaza | Use 27 distinct positions through the settled corner of historical receipt e05ae250-1. That run halted on the subsequent turn. |

Four starting headings in each direction reached 1,672 of 1,672 waypoint goals with worst endpoint XZ error 0.0513. The model uses build 1182 candidate rates with ideal pulse responses. An independent terrain replay used a foot offset of `0.060 + 0.5 × (sec(slope) − 1)`. It reproduced the horizontal tracks. Exact interval checks on 2,111 supplied floor triangles found continuous support and zero height jumps throughout. Historical height fit error was 0.00629 RMS on 663 held-out XZ positions. The seven 1182 terrain comparisons include only one sloped point. Neither the global horizontal transform nor bridge contact behavior is established on 1182.

**Remaining blocker.** The Watch obstacle export repeats eight bridge deck triangles. The review keeps the raw result and identifies exact duplicates. Even after separating those supports, Watch face 218 fails the 0.30 margin at 0.2045 on the supplied path and 0.2095 on the floor projection. Exact clipping places it entirely below terrain. Omitting it diagnostically leaves at least 0.3285 on the other Watch faces for the slope-adjusted tracks. This does not prove that the engine ignores it. No guard was relaxed. Unknown bodies and unmatched placements still limit collision coverage.

Run `python -B -m unittest tests.test_waypoint_corridor` for portable replay. From the RR2 root on LEGION, inspect the original and floor-projected polylines with the local evidence below.

```powershell
$root = 'artifacts/patch-recovery/patch-20261219-01'
$py = '.local/physical-python-link/core/Scripts/python.exe'
& $py -B scripts/waypoint_corridor.py tests/fixtures/watch_bridge_plaza.json `
  --floor "$root/connect-alignment-01/corridor-floor.obj" --offset 0.060 `
  --mesh-sha256 DC946ED32C6F9E1CF352E3EC23AA4DC40C6BB50012CCD7606C70E4C55766014B `
  --obstacles "$root/connect-watch-01/obstacles.obj" `
  --obstacle-sha256 451D37495C8BBABE85B3169DB6E0802E6F4647FE2FC68FFCE8B9E3DB53340444
```

A successful command means the review ran. Read the individual results. The ignored `connect-full-01/verified-trip.json` manifest under that root pins 29 evidence files (manifest SHA-256 `F8B5EEA74B1185F92904B2B33EEB7828E6F0FF40E2808A1C7D9CFD8C7646321D`). The tracked fixture carries the exact section data without requiring those local files.

**2026-12-19 — LEGION offline stairs, bridge and plaza replay. Keep execution off.**

The western approach reached raised goal 0 in the controller model. Combining the terrain with placement 223's ramp brought both goal snaps within 0.08 vertically. The first stair route replayed 29 waypoints and 138 pulses with final XZ error 0.147. Its margin depends on modeled height. No build 1182 traversal was observed.

| Western path | Lower bound at modeled Y | With ±0.01 Y uncertainty |
|---|---:|---:|
| Shortened 0 / 1 | 0.3419 / 0.3430 | 0.3331 / 0.3342 |
| Via stairs 0 | 0.3098 | 0.3012 |
| Compact stairs 0 | 0.3114 | 0.3014 |
| Simulated controller 0 | 0.3061 | **0.2962** |

The strict margin is 0.30. The shortened candidates used 99 supplied triangles. Extended paths used their union with local structure faces, retaining 263 triangles after excluding terrain and the four supporting ramp faces 201–204. Face 200 remains in the check even though its lip lies below terrain. Direct paths and the second stair route missed the margin. Following the reconstructed source floor at historical offsets +0.055 and +0.080 reduced controller bounds to 0.2044 and 0.2294. Recheck collision semantics for the buried lip and deck face 207 before admitting any extension. Keep the guard unchanged.

The southern detour to the eastern stairs (`structure-ramp-01/entrances/eastcourse2-sweep.json`) passed the obstacle margin at both offsets. Full geometry gave a lower bound of −0.0089 at +0.055 with 20 sampled contacts, versus +0.0132 at +0.080. At Z 3032, none of 131 probes from X 7233.95 through 7234.60 in 0.005 steps satisfied both checks at +0.055. The obstacle margin first passed at X 7234.245, while the last positive local terrain bound was at X 7234.160. Other bypasses remain untested.

Four independent build 1179 recordings cover the eastern approach, bridge and two plaza legs. The build 1182 speed model reached all 122 goals at each of four starting bearings, with worst final XZ error 0.280. Y came from recorded traces. Gaps of 17.48, 76.70 and 10.20 XZ units remain between regions. Twelve additional legs without matching zone evidence were withheld.

For saved meshes, repeat `--source-review FILE` in `waypoint_local_plan.py` to exclude hits, unresolved findings and unreviewed alternatives. Pulse playback checks saved goal heights and fresh released feedback. Missing heights remain planar. Replay the ramp regression with `python -B -m unittest -k west tests.test_waypoint_long_routes`. To check a specific mesh use `python -B scripts/verify_navigation_sweep.py PATH.json MESH.obj --mesh-sha256 SHA256 --height-error 0.01`. Exit codes 0, 1 and 2 mean supplied surface margin proved, unresolved and invalid input. No result establishes world clearance.

Local evidence under `artifacts/patch-recovery/patch-20261219-01/` includes `bridge-replay-01/summary.json`, `bridge-controller-sim-01.json`, `offline-watch-223-support-01/placement-223-support.json` and `offline-west-7134-01/sweep-01/{summary,envelopes,floor-02/summary}.json`. The local `structure-ramp-01/branch-evidence.json` manifest pins 89 files.

**2026-12-19 — Earlier terrain-only approaches on LEGION, offline only.** Using the retained build 1182 start (7134.956, 871.77313, 3066.645), the western crop supported two 25-point approaches in source coordinates. Both original Watch goals failed the 0.50 vertical snap limit (0.979 and 1.432). Moving those goals down to terrain still hit placement 223, body 192, triangle 201 on segment 23. The shortened approaches end before that structure. Neither reaches its original destination.

| Approach | Terrain endpoint XYZ | Length | Remaining 3D gap | Simulated endpoint error XZ | Minimum sampled separation on simulated track |
|---|---|---:|---:|---:|---:|
| 0 | 7212.495, 871.808, 3030.526 | 85.543 | 4.731 | 0.0455 | 0.3475 |
| 1 | 7212.508, 871.808, 3030.780 | 85.448 | 6.488 | 0.0451 | 0.3492 |

The planner selected 1 for shorter length. Approach 0 ended closer to its own goal. The original shortened polylines passed 503 sampled capsule checks. The controller simulation used the measured W speed and A/D rates with ideal planar feedback, interpolating Y from the nearest point on the terrain path for geometry checks. Its tracks deviated up to 0.2552 and 0.2255 horizontally. All 540 track samples passed against represented surfaces with radius 0.50, height 1.80 and margin 0.30 plus half the sampling interval. This leaves only about 0.022 and 0.024 extra at the ends. These are discrete samples, with no live movement or swept collision verification.

Keep route execution off. The source transform remains unqualified, with one unknown body and two unresolved placements. The four measured calibration movements agree in bearing to 0.03° and five distinct positions sit about 0.057 above two flat triangles. These points cannot establish horizontal alignment. Independent landmarks at different elevations are still needed for registration. Older bridge traces must keep their original process, build and zone evidence.

Evidence on LEGION lives under `artifacts/patch-recovery/patch-20261219-01/offline-west-7134-01/`. The terrain manifest `verification.json` (SHA-256 `F10A6B0B09B7B1A181C391CA44CDB3289D68CC5F1BDD200ACF4062609F300A59`) pins 38 files and eight inputs. Its `replayFromRr2` command reproduces the shortened plan with a fresh output folder. The model manifest `controller-sim-clearance-01/verification.json` (SHA-256 `B66941082AA06D1295483D6A40384E135666BC0A8ABA2A8AB953CF49FEC62366`) binds both simulated tracks and 20 evidence files. For a candidate and its corresponding source review use `python -B scripts/waypoint_navigation_candidate.py inspect CANDIDATE.json --source-review REVIEW.json`. Use `--receipt-record FILE.jsonl N` with the continuous route exporter to select a specific nonblank record starting at 1. The offline controller regression runs under `python -B scripts/validate_cloud_navigation.py --lane all`.

**2026-12-19 — LEGION build 1182 supervised calibration.** The reloaded client passed a fresh preflight. The active local defaults are `artifacts/tools/physical/20261219-1182-04` and `.local/waypoints-calibration/legion`. The 12-source bundle replayed with SHA-256 `B14DD2963008E584F6160A766F3DCD05BEA8344665ACD25ADF9EDBCFAB470F7F`. Waypoints doctor confirmed the calibrated pose both explicitly and with the defaults. The previous bundle is in `.local/waypoints-calibration/legion-1179-before-1182-20261219`. Prior reader registration is in `reader-before-04.json` under `artifacts/patch-recovery/patch-20261219-01/legion-calibration-05/`.

The six reviewed pulses in `trials-2/` all released with no held inputs. At a settled −69.599775° bearing, W/S/Q/E measured 1.319, 0.692, 1.307 and 1.261 horizontal units. Their bearings agreed with forward, reverse and the two strafes within 0.03° at this pose. A and D turned +29.928° and −34.076° without displacement. Do not use the net turn as a zero reference. Build 1182 XYZ measurements require a pinned foreground window, `--no-focus`, one translation key and 20–300 ms. The general build and route gates remain unchanged.

The final measured position (7134.9561, 871.7731, 3066.6450) is outside the Watch corridor. Both goals were rejected before querying the planner in `plan-current/`. The actor-based offline preview `post-calibration/local-preview.json` suggested Q toward the nearby measured strafe point. This was a prediction only. No route ran. Checks passed for 1,552 Live tests, 195 offline navigation tests, 46 calibration tests and 35 WGC checks.

**2026-12-19 — Previous LEGION reader checks.** Build 1182 self-facing, orientation and actor pose were verified in `artifacts/tools/physical/20261219-1182-03` following `ea71b93`. Three samples per reader passed in Release, from the explicit bundle and through the registered default (`pose-1182-02/` through `pose-1182-04/`). All nine secondary position and actor rotation values matched bit for bit in each comparison. The default actor sample reproduced translation exactly after the −0.06 Y offset. Renderer, heading, camera yaw and control remain unqualified. Movement preflight returned `movement-visible-client-required` without requesting focus or sending input.

Checks passed for 1,547 Live tests, 93 focused Python tests in the Windows capture environment with Pillow 12.3.0, and 35 offline WGC checks. The previous bundle remains available with its registration backed up at `artifacts/patch-recovery/patch-20261219-01/registration-1182-02.json`.

**2026-12-19 — Build 1182 movement and navigation checks on LEGION.** The same player and process yielded two positions 26.4436 XZ units apart. Native position and separately timed Lua telemetry agreed within 0.0044 per axis in both sets. The zone changed from Silverwood to Sanctum, with 46 and 51 distinct telemetry sequences respectively. The two-second motion probe was stationary. These captures establish a change between observations, with no trace of the intervening path or commanded movement.

The new start (7149.9365, 871.77344, 3059.643) lies outside the Watch corridor. Both requested goals were rejected from that position and the previous start. Both planned from the historical control. The western terrain diagnostic found a five-waypoint path of 73.7286 units. No represented body intersected the centerline, but one body was unknown, two placements unresolved and the coordinate transform unverified. The destination projects 0.975 units below the historical point. Keep navigation stopped. See `offline-plan-2/`, `offline-terrain-west-01/`, `motion-1182-01/` and `telemetry-1182-02/` under `artifacts/patch-recovery/patch-20261219-01/`. All 188 offline navigation tests passed.

Self-facing and orientation are available in the Release build from `7ff3c57`. Three samples per reader at the newer pose gave a secondary matrix angle of +54.541775° and a body bearing candidate of −54.541775°. The player-system value was −54.541779°. Agreement at a stationary pose cannot qualify heading or camera yaw. The move inspection saw a minimized window with zero client area, and the saved calibration belongs to build 1179. No input was sent. Recheck window visibility and current build identity before a fresh calibration.

**2026-12-19 — Build 1182 recovery on LEGION.** Two full scans agreed on eight modified files and 258 unchanged. Only the game executable changed among 65 RR2 inputs. All seven installed addon files matched the December 18 baseline. Executable SHA-256 `DE789D4CBFF7CAD24F2DC8E065454E25401ACAA5774A6DD3E68EB69F50378A79`. The initial zone and experience checks used `artifacts/tools/physical/20261219-1182-02`. Previous bundle `20261219-1182-01` remains available.

Two six-source captures on the first client and two nine-source captures on a later client passed separate same-session replays. The second session also recovered zone and experience. At Sanctum Watch in Silverwood, 46 distinct Telemetry sequences (15 advancing) agreed with the native zone ID and were consistent with no selected target. Comparing the separately timed state-4 capture against those frames matched all 40 stat values, level 45 Warrior, HP 18,208/18,208, current Power 100 and XP 158,578/337,592 with 84,398 rested. XYZ differed by less than 0.005 per axis. Maximum Power was native-only. These stationary observations do not establish changed-state freshness, positive target transitions, world instance, movement or route clearance. No input or game restart was issued.

Evidence is local under `artifacts/patch-recovery/patch-20261219-01/`, including `paired-replay-1182.json`, `telemetry-1182-01/` and `registration-1182-01.json`. Checks passed for 1,529 RR2.Live tests, 35 offline graphics probe checks and 246 focused Python tests. Another 42 Python tests were skipped.

**2026-12-06 — post-patch recovery on LEGION.** The RR2 launcher reverified the December 5 pinned shared capture against current installation metadata and independently rehashed the executable. The shared full-content capture recorded 266 unchanged files, RR2 found all 65 selected files unchanged, and the seven installed addon files matched their baseline. Four pre-existing line-ending differences against the repository persist. Build 1179 retained executable SHA-256 `df954b798331e18359be62a31cc74b49fc3f50b87385ebb080a5448256322c01`. Same-process read-only acquisition and offline replay passed for nine native sources on PID 20676/start ticks 639320876087199714, including position, HP, Warrior Power, XP and 40 raw stat candidates. Independent Lua/native zone and target replays agreed on Sanctum and no selected target across 64 unique Lua sequences, including 15 advancing frames. All 13 focused recovery and admission tests passed. Local receipts are under `artifacts/patch-recovery/patch-20261206-01/`. File summary SHA-256 `85473ebcc53232f9be24606d0a18d445fde7c90b86291ad9d259ef406b3b6037`. Evidence covers read-only same-build acquisition and replay. Movement, positive target transitions, controlled restart and full runtime compatibility remain unqualified.

**2026-11-28 — Windows hosted CI path and readiness recovery (LEGION).** The full hosted run at `0ab2d80` passed all 1,966 .NET tests, formatting, native publication and contracts; Python reported 5,249 passes, 87 failures and 97 skips. Reproduced the Windows 8.3 TEMP alias locally. Fourteen fixture files now use canonical paths for positive receipt, bundle, SDK and launcher cases; the prepared-presenter fixture explicitly supplies its mocked startup result. Two existing failures exposed creation bugs: physical control config now persists the canonical shared journal path, and archive packaging expands its directory prefix before deriving relative names. Existing ownership, containment and identity checks remain intact. Four focused batches passed under an actual short TEMP alias: **392 passing cases, 11 existing retained-artifact skips**, with 166 additional reported subtest passes. Separately fixed GUI fixture startup readiness to require a published pose, idle state and no active request; two deterministic regressions and all **188 hosted fast navigation tests** passed. Full CI for the combined PR head and branch-protection enforcement remain pending.

**2026-11-28 — local route feedback replay and height precedence (LEGION).** Added `waypoint_feedback_replay.py`, an input-free JSON CLI for four SHA-pinned retained sources: route, checkpoint, externally pinned continuous `go` run, and its single-record native receipt. It binds historical build/process/player identity, preserves the checkpoint, and diagnoses only a complete 3–64-sample constant-height two-point leg during one successful W-only hold. STOP, turns, survival interruption, ambiguous guides, truncated paths and current `play`/`resume` receipts refuse. UTC differences remain historical timing, not current admission or monotonic proof; replan suggestions never retry or send input. Separately reproduced and fixed wrong-height observations being mislabeled as off-corridor detours by checking the existing interpolated height bound first. Two regressions failed before the fix. Three delegated file-owned tasks supplied implementation, geometry correction and review; coordinator corrected the actual producer-shape mismatch before integration. Final offline navigation gate **186 passed (26 planning, 96 adoption, 64 progress)**; links and whitespace passed. Added replay tests to the Linux and Windows progress lane. Full PR CI and real retained-route acceptance remain pending.

**2026-11-28 — measured stationary pause interval (LEGION).** Hosted run `46073746140` at `1b0e061` passed all process-exit fixtures, 445 core and 1519 live tests; the sole failure was a pause-anchor fixture reaching `control-pause-not-settled` before its intended displacement check. A new deterministic early-wake regression reproduced the minimum-delay assumption locally. The continuous follower now measures the 150 ms minimum with a monotonic clock, awaits any remainder, and checks cancellation, STOP, current target and released inputs after each wake. Independent observation-time, position, heading and height checks remain unchanged. Removed the fixture-only 25 ms margin. **94/94 focused tests passed**, with targeted formatting and Git whitespace verification; full hosted retest remains pending.

**2026-11-28 — hosted timing fixture isolation (LEGION).** The second hosted run (`45891103506`, source `8a44dd1`) passed Windows navigation and Linux checks; the full Windows gate still failed three .NET fixtures involving disposable-process exit and stationary-pair timing. Grouped the four real-time fixture classes in a nonparallel xUnit collection, independently wait for each killed child's kernel handle to signal, allow a bounded 30-second child-start handshake, and give the stationary-pair fixture a 25 ms timing margin. Production identity, lease, freshness and watchdog behavior is unchanged; no assertions or tests were removed. Recovered validation job `rr2-1127-ci-timing-focused-gate` completed with **93/93 tests passed**, formatting verification and whitespace checks successful. Full hosted retest and required-check enforcement remain pending.

**2026-11-27 — first hosted CI run and portability correction.** Run `45890539972` for `316c140` confirmed Linux progress/link/whitespace checks and Windows dependency installation, locked restore and Release build (zero warnings/errors). Windows fast navigation had 25 failures and two errors in its 96-test adoption lane: canonical path comparisons rejected 8.3 TEMP aliases in synthetic destination fixtures; one mailbox case also failed before route creation. Canonicalized fixture roots in `test_waypoint_destination_plan.py` and `test_waypoint_cli_gui.py`, preserving production checks and improving the failing mailbox assertion diagnostic. LEGION navigation gate passed 175 tests after the first correction, then both focused mailbox tests passed after the second. Full hosted .NET gate passed 445 core and 1517 live tests but failed three live-project tests: `SimulatedTwoBendsKeepForwardHeldWithinCorridor` (pose-stale), `OtherProcessCrashReleasesKernelHandle` (child readiness timeout), `WindowsSession_RevalidationDetectsActualProcessExit` (null failure). These require investigation; no production guard relaxation or skipped tests. Hosted retest and branch protection are pending.

**2026-11-27 — continuous integration foundation.** Added `.github/workflows/rr2-ci.yml` for worker pull requests and pushes to `codex/modular-foundation`, using pinned GitHub Actions, read-only permissions, cancellation of superseded runs, parallel hosted Windows navigation, Linux portable checks, and the existing full Windows offline validation gate. A stable `RR2 required gate` succeeds only if every dependency job succeeds. All 175 navigation tests passed in a fresh LEGION Python 3.14.10 venv without third-party packages; repository link and whitespace checks passed. Hosted workflow acceptance and branch-protection enforcement still need verification. The coordinator must review green CI before integrating worker PRs. No live game access, deployment, additional paid runners or API agents.

**2026-11-27 — navigation development batch 1.** Added `scripts/waypoint_feedback_window.py`, a deterministic bounded-window diagnosis using the existing unfinished-leg `RouteProgress` geometry. It distinguishes forward progress, stationary/no-net-progress candidates, pauses, near-waypoint observations, sparse feedback, off-corridor and height-context refusals. Vertical/duplicate planar legs cannot produce a stall; the route cursor never advances and no input or automatic retry occurs. Freshness, owner/epoch, STOP and actual translation intent remain caller prerequisites. The new cloud test runner supports `--jobs 3` for independent offline lanes. Final LEGION gate: planning 26, adoption 96, progress 53, **175 tests passed**, Git diff check passed, elapsed 22.8 seconds; no material wall-clock improvement over the earlier sequential baseline is established. Actual Codex workers remain unavailable from this chat; GitHub connector access verified, direct Linux sandbox clone failed DNS resolution. No API agents or live movement were started. Next: integrate the classifier with the existing admitted-route outcome feedback and retain bounded, review-only replan decisions.

**2026-11-27 — OpenAI cloud workflow foundation.** User requested hybrid cloud/local development to improve throughput. Root AGENTS.md now permits isolated repository-only cloud workers without changing the single physical-host boundary; `docs/workflows/codex.md` documents Codex Cloud environment setup, three independent file-owned worker lanes, review/integration and cost boundaries. Added `scripts/validate_cloud_navigation.py` with explicit planning/adoption/progress test allowlists and host-tool environment isolation. On verified LEGION/Python 3.14.10 the three lanes passed **26 + 96 + 45 = 167 tests** and Git whitespace check. Actual Codex Cloud environment creation, Linux compatibility and cloud task execution remain unverified; no API keys, paid automation, scheduled tasks, physical controls or game files were uploaded.

**2026-11-27 — current-position local path planning.** Added `--from-current --session ID` to `scripts/waypoint_local_plan.py` using the existing exact-session read-only pose admission. It requires a bounded identity transform pinned to the host/build/player, checks the initial and post-query pose, rejects stale/repeated timestamps, process or STOP epoch changes and planar/vertical drift, and rechecks source hashes. Explicit coordinate mode remains offline. **122 focused tests passed**, including eight additional current-pose regressions. A real retained Watch Detour query bracketed by explicitly synthetic pose feedback produced a 3.335148-unit route (`artifacts/local-path-plan-watch-20261127-synthetic-feedback/plan.json`, SHA-256 `CC92D515D5B2CD0B309BFA838D94D0AC0EC49B6E7CED98FE79C0EEC1EC421A65`). This is not live position or traversal acceptance. LEGION Waypoints status returned `session-not-found`; no live helper was launched or input sent. The mapped-obstacle current-position mode remains unsupported until its native transform is qualified.

**2026-11-27 — local navigation reprioritized.** On verified LEGION, reused the existing RiftWorld/Recast4j toolchain and added `scripts/waypoint_local_plan.py`, a deterministic coordinate-to-route planner with up to four explicit alternative approach goals. It selects the shortest complete surface path plus endpoint projection distances, refuses excessive snaps/off-mesh/partial results and retains source hashes. Both saved Detour and mapped-obstacle backends use existing peer planners; mapped-obstacle selection requires complete coverage and matching independent verification of the exact polyline and physical capsule. Actual saved Sanctum Watch mesh run returned two complete candidates of 3.335148 and 1.656813 units, selecting the shorter demonstration approach. Replanning from the intermediate point rejected an out-of-scope goal and returned the remaining 1.678335-unit path. Final repeat reused the local mesh without relocating it. Receipts `artifacts/local-path-plan-watch-20261127-r1/plan.json` SHA-256 `9F68F268B9F95639B75BB2563ADA810796C8FE23B350AE0F499DCF27B866ABC4`; `artifacts/local-path-plan-watch-20261127-r3/plan.json` SHA-256 `5BA3F0E88AC3E961BFED4B78A8AD3CBB65193A14AC8B61805E62F57D050A2C5C`. These are offline source-coordinate candidates, not current live location or qualified movement; mapped-obstacle receipt validation uses synthetic fixtures because a usable local mapped layer was not found. Candidate/draft schemas explicitly refuse direct playback. No game input, loaded route changes, peer edits or new movement authority. Next: supply a verified local obstacle layer and integrate qualified local planning/feedback with the existing continuous follower rather than introduce a second input controller.

**2026-11-27 — published release and post-patch deployment checkpoint (LEGION).** Built and registered the native reader/WGC bundle from `edeb6a8` with pinned SDK 10.0.302, preserving the previous registration and bundle. Release reader SHA-256 `ACB20F67636ECDB019495C504622B65E843494AF9B1D53490E5C4DBEE7F12812`. Fresh nine-source live capture/replay matched the development capture on all 40 stat candidates, position, HP, Power and XP (158578/337592). ReaderBridge generations 9000/9003 replayed. Original file checkpoint and archived executable still match current build; metadata matches 266-file retained inventory (not a fresh full-content scan). Nine of ten dependencies ready; existing Workbridge desktop runner files missing. Waypoints startup check passed, no motion tested. Full Release build and 1965 .NET tests passed; corrected a test-only formatting defect and reran build, .NET, format, published smoke, Lua/C# contracts and helper mocks successfully. At checkpoint the bounded full Python suite remained in progress; no complete gate claimed. Job/log and rollback details in [post-patch handoff](handoff-2026-11-26-legion-postpatch.md#november-27--published-reader-recovery-checkpoint). No gameplay input or game-memory writes.

**2026-11-27 — Experience history and same-level comparison.** Added native Experience pair/history comparison to the existing replay CLI. Valid same-level normal-domain endpoints with matching baseline, required XP and level-limit candidates expose accumulated-XP and progression-fraction differences; raw rested differences are separate. Level transitions, changed progression parameters, anomalous values and missing captures never contribute an inferred cross-level or gap-spanning XP total. New lightweight four-source LEGION build-1179 snapshot (PID 24992) returned 158578/337592 XP, level 45, raw rested 84398, matching phase 18. The phase-18/19 pair replay reports zero within-level XP and rested difference; phase-11/18/19 history has one comparable unchanged segment, one unavailable segment and null overall net XP difference. New summary `artifacts/postpatch-20261127-phase19-experience-state/summary.json`, SHA-256 `10B9981E36661952A1F9581B856150121146A8C534B4CA85F8B9BC4F7C270D03`; pair `artifacts/postpatch-20261127-phase19-experience-pair.json`, SHA-256 `D2C9BC0C9111327667A32AC1BE44BCFF033F8FA69E62022650E5C674B684EFA9`; history `artifacts/postpatch-20261127-phase19-experience-history.json`, SHA-256 `7B9FB664F88C26FCA0DF68572501F444AF814F7E15DA7249EABF419FA4340E59`. **113 focused tests passed, 26 skipped** (historical local artifacts unavailable). Nine synthetic history tests cover gains, negative/zero deltas, level transitions, parameter changes, gaps, anomalous fractions, rested absence, epoch guard and CLI. First regression run exposed an absent optional experience key in a legacy CLI fixture; fixed by retaining conditional summary projection. Live changed-state behavior and API agreement remain unverified. No game input or process writes, published reader unchanged.

**2026-11-27 — integrated native Experience into the composite player-state workflow.** Added optional `--include-experience` using the existing exact-build, read-only `experience-values` source. Collector and replay share one-shot source contracts, verify the nested seed's self key and epoch, pin source SHA-256, enforce acquisition order and rederive the candidate values before publishing. Existing source layouts remain unchanged when the flag is omitted. Fresh LEGION build 1179/PID 24992 acquisition with stats, zone, Power and Experience completed in 28.1 seconds: nine sources, level 45, HP 18208/18208, Power 100/100, 40 raw stat candidates, accumulated XP candidate 158578/337592 (46.9732695%), raw rested 84398, matching zone endpoints. Summary SHA-256 `B6F542831200E3AA9C0504679C7191A48CB2D5850E236B2733922740D623D447`; experience source `091BBABF2F8C1AB8C98319A4B2CC00B1CB9DCE027A545F6C78AC8297854C8469`; independent replay `92CA7261FD3AB9D04A24B322C64101DB2298795DF726961868912E6C81BAE8CA`, all under `artifacts/postpatch-20261127-phase18-composite-xp/`. The retained phase-11 eight-source bundle also replays unchanged. **120 focused tests passed, 26 skipped** (historical artifacts unavailable). Regressions cover combined Power/XP, missing XP, wrong self key, nested epoch drift, reversed timestamps, altered source hash and forged projection. Explicit Debug reader used; registered published bundle untouched. No game input or writes. XP history and independent API/changed-state qualification remain outstanding.

**2026-11-27 — complete build-1179 native experience candidates recovered.** Verified the remaining key/hash/cache lookup against the archived executable, migrated the existing guarded needed-cache reader, and obtained a fresh LEGION PID 24992 source with level 45, required XP 337592, accumulated candidate 158578, raw rested 84398 and level limit 70 (46.9732695% progression candidate). Mode 0, raw record 4214978, baseline 4393992. Source SHA-256 `54991C769B972C5968B09FB8C7F06D96A8EDD44BD64B2DF366A0F13D737171C4`. Replayed the earlier partial and current full receipts: same identity, self key, raw record, level, cap, baseline and rested candidates. **19 .NET and 109 Python tests passed.** Existing historical and partial report support retained. Debug reader used, published bundle untouched; independent API parity, changed-state and restart qualification remain open. No game input or memory writes. See [native player-context candidates](reference/native-player-context-candidates.md#build-1179-complete-native-experience-candidates-2026-11-27).

**2026-11-27 — live build-1179 partial experience values.** Recovered the cap/baseline and rested-value paths with current-build type-reference checks, preserving the historical needed-cache recipe. Live direct and physical-wrapper reads on LEGION PID 24992 returned level 45, limit 70, baseline 4393992, raw rested 84398, status `needed-recipe-unqualified` with needed/accumulated null. Native receipt SHA-256 `45979A03C74C6EF4082AB3E539FA2D27664A27A1D9F560C110C02467F7A18769`; wrapper source `A26270F3644FCCB16B81E37651E697FBB445C3C1DBEAAD8EF0B0A340450323E0`. Added `--read-native experience-values`, exact SHA admission, partial-state and type-reference validation. **18 .NET and 106 Python focused tests passed.** Required-XP cache traversal still unqualified, no independent API parity or changed-state/restart claim. Explicit Debug reader used, published bundle unchanged. See [native player-context candidates](reference/native-player-context-candidates.md#build-1179-partial-experience-values-recovered-2026-11-27).

**2026-11-27 — live build-1179 raw experience seed recovered.** Verified cached player-system/context getter chains, reused the existing exact-build owner lookup and C# bounded seed reader, and added explicit SHA admission and the physical `experience-seed` projection. Fresh LEGION PID 24992 raw read returned 4214978, record level 45, float 0, indexed seed 0 of 40 slots. Source SHA-256 `6E57CB69C1E884089E09B10EBF43E25CA96F2D214BD270DB8DD654508304B1A1`; offline replay matched the earlier phase-11 process/module/self key/level. Raw fields are not calculated or API-qualified XP. **15 .NET and 95 Python focused tests passed.** Used an explicit newly built Debug reader; published bundle untouched. Historical calculated-XP gate remains unchanged. Further provider/type proof and changed-state/restart qualification pending. See [native player-context candidates](reference/native-player-context-candidates.md#build-1179-raw-experience-seed-recovered-2026-11-27).

**2026-11-27 — Experience helper discovery and legacy validation correction.** Independently decoded 155/155 instruction boundaries covering the current-build needed, baseline, rested-provider and shared level-limit helpers. Static semantics and the lazy-provider initialization caveat recorded in [native player-context candidates](reference/native-player-context-candidates.md#build-1179-experience-helper-semantics-2026-11-27), with two source-hashed local receipts. Reproduced and corrected the legacy Python validator's rejection of a valid owner-type refusal and acceptance of contradictory limit/rested/overflow reports; checked int64 intermediate arithmetic now mirrors the C# producer. **61 focused tests passed**, including seven new synthetic regressions. Current-build native XP ownership and values remain unqualified; no live acquisition, game input, or native reader build-gate changes.

**2026-11-26 — build-1179 Experience callback independently identified.** Reused existing RRE Capstone 5.0.7 and Iced x86 1.22.0 against the exact-SHA archived executable, with agreement on 206/206 instruction boundaries across the three candidate windows. Candidate A is `Inspect.Attunement.Progress`; candidate B is `Inspect.Experience`. Current-build normal accumulated/needed/rested field emission and the signed -1 omission branch are statically confirmed. Recovered the first producer's five chained unwind fragments with another 97/97 matching instruction boundaries. The alternate rested path's owner equivalence and deeper needed/baseline providers still need qualification. Four retained source receipts and exact-build findings are recorded in [native player-context candidates](reference/native-player-context-candidates.md#build-1179-experience-callback-independently-decoded-2026-11-26). Offline only; no live XP or native-reader migration claim.

**2026-11-26 — build-1179 experience static migration evidence.** Reused the exact-SHA archived executable and existing offline PE field-reference scanner. Located all three Experience result fields, two unique unwind ranges with all three RIP-relative LEA candidates, and a current-build metadata group directly associating `Inspect.Experience` / `result@exp` with `accumulated`, `needed`, and `rested`. Candidate instruction boundaries, actual callback identity, and native XP locator are still unverified; the older native reader build gate is unchanged. Three SHA-pinned local evidence receipts and migration limits are recorded in [native player-context candidates](reference/native-player-context-candidates.md#build-1179-experience-api-migration-evidence-2026-11-26). Offline inspection only.

**2026-11-26 — new process recovery and saved API progression.** Verified LEGION's new RIFT process PID 24992, start ticks 639313044653553067, exact unchanged build-1179 executable SHA. Fresh eight-source player-state capture and independent source replay succeeded: level 45, same self-key candidate and native zone ID as the earlier PID 15076, HP 18208/18208, two Power samples 100/100, all 40 ordinary/unbuffed stat values matching across epochs. New summary `artifacts/postpatch-20261126-phase11-new-epoch/summary.json`, SHA-256 `1D95417162C5BB8DEA47C27BE21457FEBA0919A82D6CB4716353FC4C4D196F3F`; cross-epoch comparison `artifacts/postpatch-20261126-phase11-cross-epoch.json`, SHA-256 `C8C321309B0B9723A6CA52729E2FA8D31E7D20D2D841155AB87DCBB156A45701`. Cross-epoch comparator now exposes context-bracketed Power endpoint numeric differences only when the self-key and recipe candidates agree; no continuous trace, action causation or restart-qualified identity is claimed. Added `--progression-only` to the existing saved API export comparator: reuses the RRE v0.4.14–0.4.23 Experience contract, source pin and player-ID checks, compares level candidates and distinguishes absent/failed/empty/partial/complete Experience data. A normal-domain accumulated/needed fraction is explicitly historical; no cap or level-up inference. **109 focused tests passed, 26 skipped** (unavailable retained artifacts); real native replay plus a clearly synthetic API reference passed end to end. Current live API experience values remain unavailable, and the older native XP reader's build gate is unchanged. No gameplay input, restart, process modification or peer-repository changes.

**2026-11-26 — offline native Power history.** The existing player-state replay now exposes context-bracketed Power in its single, pair and history CLI summaries. Retains observed extrema, within-burst current/maximum changes and separate boundary differences. Incomplete histories preserve missing captures and never infer a delta across those gaps; differing recipes are not comparable. Replayed the original phase-9 eight-source LEGION snapshot (two samples at 100/100) and the phase-3/phase-9 history on the same process. One capture has Power, one does not; no comparable Power boundary or net historical Power delta is claimed. All 40 stat candidates agree across the two captures. History `artifacts/postpatch-20261126-phase10-power-history.json`, SHA-256 `ADB2BA8B7DD3A15FACF7E06DA7BCD64A7B52BFC1F4AA63B32DFAA1A85FF9918E`. **100 focused tests passed, 26 skipped** (historical host artifacts unavailable), including transient depletion/recovery, missing captures, maximum changes, epoch and context checks. The native experience reader remains bound to the older executable; no unverified build pin or progression semantics were changed. Offline only; no new live acquisition or input.

**2026-11-26 — consolidated Warrior Power retrieval.** Optional `--include-power` on the existing physical player-state collector adds the native Power burst and a subsequent player-context read. Acquisition and replay use one ordered source list; Power has process/module/build identity but no independently returned unit key. Both surrounding player-context candidates must match the same Warrior key, and the complete source receipt must replay before publication. Existing default and historical source layouts remain unchanged. Fresh LEGION build 1179/PID 15076 acquisition returned eight sources, two Power samples at 100/100, HP 18208/18208, level 45, 40 raw stats and matching zone/context endpoints. Summary `artifacts/postpatch-20261126-phase9-composite-power/summary.json`, SHA-256 `2CB323275C84B9648F8EBE2866A90D8AA6F6CD2571999D4A7494127F8CC66FBA`; independent replay SHA-256 `42DDDFE7B3A845B9A9A8CAFB5E4E6E2674CD9A998312A475DEFC5739E76EBF17`. Comparison with phase-3 native state (same epoch) matched all 40 stat values with zero XYZ/HP delta; comparison SHA-256 `C27C75E8F25E3A86CFF23531609A4F11E9C08E8CDF658F64C46416D0FAEF92F1`. **87 focused tests passed, 26 skipped** (historical local artifacts unavailable). New synthetic regressions cover end-to-end sources, unsupported build, changed self, reversed time and forged unit-key claim. No game input, process writes, reload, or restart. Power attribution remains contextual, not independent unit identity; changed-state semantics and independent API stat verification remain pending.

**2026-11-26 — ReaderBridge fourth-attempt replay and Power evidence reuse.** The earlier bounded confirmation improvement permitted a fourth capture attempt, but replay still rejected its source filename. Reproduced the failure with a complete synthetic four-attempt capture, then shared the capture/replay limit; a fifth attempt remains rejected. Both retained LEGION ReaderBridge captures replayed successfully. Added offline `replay_readerbridge_v3.py --power-bracket COMPARISON_JSON` to rederive the previously retained native-before/Lua/native-after Power comparison, checking source digests, matching process identity, original decoded Lua packets, native sample ordering and recorded projections. The actual phase-5 bracket (`artifacts/postpatch-20261126-phase5-power-seeded-bracket/comparison.json`, SHA-256 `06632FD518835208AC57F3D67D7EF2E8A431448AADC288C01A11121DD85001F4`) replayed with four native and two Lua samples at 100/100. Lua maximum may be an addon default; native per-unit identity, changed-state and restart qualification remain unverified. **68 focused tests passed**, including altered hashes, owner/time drift, changed values and synthetic fourth-attempt replay. No new live process acquisition, game input, GUI changes, saved-variable access or peer-repository modifications.

**2026-11-26 — offline player-stat reference comparison.** Existing phase-3 native state and independently replayed RR2A1 captures on LEGION build 1179/PID 15076 correlated all 40 available raw stat candidates to the matching player ID; maximum XYZ difference 0.003003 units, source gap 120.5912699 seconds. Correlation `artifacts/postpatch-20261126-phase7-stat-correlation.json`, SHA-256 `9C8EAF6DC0071AFA13539590C039EA6343CD74AA76B9ADC93AA5024579FEFB68`. The Lua packets establish identity/XYZ candidates, not the actual stat values. Reused the existing RRE saved-snapshot JSON contract in new offline `scripts/compare_saved_api_stats.py`: replay verified native state, check an independently supplied export digest and exact player ID, compare all 20 ordinary and 20 Unbuffed names with explicit missing/unavailable/noncomparable outcomes. Names follow the historical Inspect.Stat API reference and native labels. The reference export's original-source hash is a claim, not independently reverified; no build/epoch/time or freshness qualification is inherited. Existing November 24 saved-variable metadata indicated a potential Atank reference, but its parser invocation was blocked, so no real reference values were extracted or compared. Synthetic-reference end-to-end smoke on the real retained native state correctly produced 2 equal, 1 different, 36 missing and 1 not comparable. Registered Python focused tests: **60 passed, 26 skipped (unavailable retained host-specific artifacts), 25 subtests passed**. No game or peer-repository modifications. Usage: `python -B scripts/compare_saved_api_stats.py --state-summary NATIVE_SUMMARY --reference EXPORTED_RRE_JSON --reference-sha256 EXPORT_SHA --output NEW_COMPARISON_JSON`.

**2026-11-26 — reconcile older branch receiver integrity fix.** Fresh remote comparison found two old documentation-only commits on `origin/main` and one receiver-pin/test commit (`f20d8d1`) on `origin/codex/rr2-standalone-receiver-pin-20261106`. The current receiver has since gained immutable journal support (`f56c930`); importing the older source pin would be incorrect. The shipped LF bytes match the current Git blob at SHA-256 `0381F680127D545E67B95F3DBDC1376C3EAED8618C365DD8AAC55A278AA8E096`, not the stale managed receiver pin. Adapted the older branch's cross-platform AST/hash regression, reproduced the failure, corrected the current pin without weakening exact-byte admission or replacing receiver source, and ran the receiver, migration, bundle and startup fixtures: **35 passed, one skipped**. No receiver deployment, task registration, game input, or live process changes. Older README/roadmap changes were not merged because current development has materially superseded their scope; the separate branding asset remains available on the older branch.

**2026-11-26 — ReaderBridge bounded confirmation recovery.** The first live Power bracket found its sole valid generation on attempt three; a later auto-map run found one on attempt two but no advancing confirmation on attempt three. Reproduced the late-match and stalled-third cases in offline fixtures before correction. Preserve the normal three-attempt budget when no valid generation exists; allow at most one additional attempt when exactly one has been captured, retaining the strict same-player companion, packet, time and sequence checks. Candidate rejection reasons now appear in progress output. **144 focused tests passed, one skipped.** Fresh LEGION auto-map on build 1179/PID 15076 captured sequences 5759 and 5768 in three attempts and source replay matched native/Lua player level 45; result `artifacts/postpatch-20261126-phase6-readerbridge-auto-final/result.json`, SHA-256 `D665EFA3F53CF205D0E73FD926E5557BA71A9D20FB284E97442DF46D7EE47E64`. Fourth-attempt behavior is offline-tested, not live-exercised by the successful capture. No input, no GUI changes; operational readiness and changed-state semantics remain unqualified.

**2026-11-26 — LEGION native Warrior Power retrieval.** `physical_rift.py --read-native power` now calls the existing C# `sample-power` reader with an explicit supported SHA, bounded samples, strict multiline receipt parsing, process/build/count/time validation and source SHA-256. Unknown builds fail closed; zero is valid. No locator changes. On build 1179, PID 15076/start ticks 639312735157524276, direct and wrapper samples both completed 5/5 at 100/100 with advancing clocks. Wrapper source SHA-256 `9379EEFB7AF4CFBD93F3AFB076C721BFE22A60D7AE9155E5145A5056CFF569AD`. The first ReaderBridge auto-map bracket found only one matching generation in three attempts. A separate fresh native-before/seeded ReaderBridge/native-after bracket on the same process then captured sequences 5551 and 5558 and replayed both packets; four native samples and two Lua generations agreed at 100/100. Comparison `artifacts/postpatch-20261126-phase5-power-seeded-bracket/comparison.json`, SHA-256 `06632FD518835208AC57F3D67D7EF2E8A431448AADC288C01A11121DD85001F4`. Static same-process agreement only: independent native per-unit identity, spend/regeneration and restart qualification are not established, and Lua maximum may be a default. **147 focused tests passed**. No gameplay input, focus change or process writes. Earlier full-suite validation was cancelled during Python execution at 25%, not passed.

**2026-11-26 — LEGION nearby-unit and ReaderBridge post-patch recovery.** On exact build 1179, PID 15076, start ticks 639312735157524276, two new read-only nearby captures returned 8 then 7 units within 35 horizontal units, with 7 then 6 name and numeric-level candidates; both original-source replays passed. First report SHA-256 `E4A7A31ABD0289A492FEEFEE70595086FCD41395085A66ABFFE498A3E95486F5`, repeat `80DF00AFDAD9893D1FA1B4F4D2996351D7188CF261674BF5DA49D1A719E106C6`. A separate raw-position comparison matched exact unit IDs and entity addresses for all eight first-sample units: Atank stayed stationary, five NPC candidates stayed stationary, two changed by 5.463 and 2.653 three-dimensional units, and the third changed by 4.031 units to 38.315 horizontal units (outside the radius). This is sequential same-epoch candidate evidence, not independently qualified motion. Comparison `artifacts/postpatch-20261126-phase4-nearby-repeat/identity-comparison.json`, SHA-256 `E15B82F69AAFA0F90FBF5EB73394169A6A02F4F7E0FA017E910E63D18C988A11`. Fresh bounded ReaderBridge auto-map captured advancing sequences 3664 and 3673; replay matched native and Lua level 45, Lua HP 18208/18208, Power 100/100 (published maximum may be a default), no target. Result `artifacts/postpatch-20261126-phase4-readerbridge/result.json`, SHA-256 `80B70D41298A48CCBE34CA8BC29C0654B66A2DE67F72A0208D2285A88763AE7C`. **85 focused tests passed, one skipped.** Full gate at source HEAD `14d9c89f283b1eb588e45a10f7ef724e8179db0a` passed locked restore, Release builds (zero warnings/errors), all 1,958 .NET tests, format, synthetic native publication, Lua/C# contracts and helper mocks; the Python sweep and terminal full-gate result were still pending at this checkpoint (`artifacts/validation-legion-20261126-phase4-14d9c89.log`). No production changes, game input, focus changes, memory writes, reload, or restart. Positive selected-target transitions and independently qualified player movement/heading remain pending.

**2026-11-26 — LEGION live composite and RR2A1 recovery.** Four additional offline telemetry/player-state test fixtures now isolate native reader registration. The same 200-test batch improved from 24 failures, ten errors and two skips to **198 passed, two skipped**, with no shell-wide overrides or production changes. The fresh six-source player-state capture (`artifacts/postpatch-20261126-phase3-player-state/summary.json`, SHA-256 `DD0FEA5808D6B4195819517B69D9D3A7BF12E166F5BFBEB2819136AEB3102B2C`) replayed successfully. Cross-epoch comparison against November 23 PID 43544 matched the zone, self-key, HP and all 40 raw stat candidates on current PID 15076; comparison SHA-256 `A42B68138CC3E24F559A972CF4183C44BB9BB3CFBD8B96F1C0D280263ED57435`. Fresh RR2A1 capture (`artifacts/postpatch-20261126-phase3-rr2a1/summary.json`, SHA-256 `F45AD26C00038C73253EA6F512BD45B5814C541CB9747366E8AC4F9A5E0637BA`) found 8+4 advancing snapshots, sequences 5207–5214 and 5220–5223. Focused second pass succeeded without broad retry; native/Lua XYZ agreed within 0.003003 units per axis. These are unbound/static candidate comparisons, not nonce-bound RR2R1, controlled restart or movement proof. No gameplay input or focus change.

**2026-11-26 — additional offline fixture isolation.** An adjacent 133-test run reproduced seven failures and four errors (RR2A1 collection, RR2R1 resume, movement-calibration preflight). Five further test classes select the synthetic debug reader per test, including the RR2R1 1179 fixtures. The identical 133-test run then passed without any shell-wide override; the changed-reader resume test now exercises its synthetic reader instead of the registered bundle. Both focused batches total 276 passing tests. Production source and machine registrations are unchanged.

**2026-11-26 — LEGION Waypoints readiness and native test portability.** On build 1179, Waypoints `--check` accepted the registered LEGION calibration seed for fresh PID 15076 (same build and player key, different process epoch), with no input. The physical dependency audit passed nine of ten workflows; Workbridge desktop capture still lacks `dist/desktop-ui.mjs`, `dist/desktop-capture.mjs`, and `dist/desktop-turn-admission.mjs`. A new passive selected-target read correctly returned an unavailable candidate (zero getter; no selection). An ordinary 137-test offline run reproduced 62 failures and five errors from local tool registration leakage into synthetic reader fixtures. Eleven test classes now explicitly select the debug fallback and clear inherited reader overrides for each test, restoring the environment afterwards. The same selection plus the existing admission tests passed **143/143**, with no production changes. Positive target transitions, actual movement, full restart and full-repository validation remain pending.

**2026-11-26 — LEGION post-patch recovery passed for the unchanged 1179 installation.** Shared pinned evidence found all 266 installation files unchanged; RR2 rechecked inventory, executable SHA, selected files and the installed addon. Ten of eleven read-only native commands completed; the target-name command correctly refused the empty selection. Independent source-hashed Telemetry replay matched Sanctum and no-target candidates across 69 unique source frames. The offline recovery/admission fixture was isolated from the host's reader registration; 13 focused tests passed, and the larger isolated run passed 197 tests with four skips. Positive target transitions, controlled restart, movement/heading qualification and whole-repository validation remain pending. [Recovery handoff](handoff-2026-11-26-legion-postpatch.md)

**2026-11-23 — physical launchers skip Python environments that fail to start.** On LEGION, the Waypoints, observation, audit and setup commands now recover when a copied virtual environment points to a missing base Python. Setup also found a healthy interpreter after a broken PATH entry. Explicit interpreter selection still takes precedence. In a scratch checkout, the setup command recovered a junction pointing to a broken virtual environment and verified all five configured interpreter paths. **115 focused tests and 87 subtests passed.** The startup audit passed nine of ten dependency checks. [Python startup and registration](workflows/development.md#prepare-local-physical-python-environments)

**2026-11-23 — Workbridge discovery selects a compatible local Node.** On LEGION, simulating an unusable default runtime previously stopped discovery. The startup check and temporary client registration now find Node 24 on PATH and read the active service's tool catalog. An explicit unusable runtime still blocks. The main startup audit passed nine of ten checks, with Workbridge capture blocked on three missing runner files. **100 focused tests and 76 subtests passed.** [Workbridge client setup](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-23 — the cumulative portability changes passed full validation on LEGION.** A clean checkout at `f69604b` selected .NET SDK 10.0.302 and registered Python. The gate passed **1,958 .NET tests, 5,197 Python tests and 4,659 subtests**, with 100 Python skips. A separate fresh checkout used its own local registrations with the shell overrides cleared. It passed nine of ten startup checks, reproduced the 30-point retained Watch route and the six-waypoint saved route with two stops, and verified regenerated Rerun recordings for the copied WGC and DXcam scenes. The scene projections matched the recorded placements and all 20 source-file hashes stayed intact. Workbridge capture still requires three runner files in the active deployment. [Full validation log](../artifacts/validation-legion-f69604b.log) · [Fresh checkout and replay results](../artifacts/fresh-portable-startup-legion-f69604b.json)

**2026-11-23 — Rerun startup reports viewer and exporter readiness separately.** On LEGION, an installed viewer previously reported ready even though its standalone location had no export Python. The audit now reports the working viewer and unavailable exporter independently. A registered complete environment passed both checks. The pinned SDK wrote a synthetic recording, `rrd verify` accepted it, and the temporary file was removed. A mismatched SDK version was rejected in the probe fixture. **100 focused tests and 46 subtests passed.** [Rerun readiness results](../artifacts/rerun-viewer-exporter-preflight-legion-20261123.json)

**2026-11-23 — Qt startup checks the Windows platform plugin.** On LEGION, a copied PySide6 environment missing `qwindows.dll` previously reported ready. The audit and setup now reject the missing plugin, and the audit rejects a renamed library with the wrong platform key. A compatible explicit plugin and the complete registered environment passed. The check loaded the library without creating a Qt application. **50 focused tests and 17 subtests passed.** [Qt platform verification](../artifacts/qt-windows-platform-preflight-legion-20261123.json)

**2026-11-23 — DXcam startup checks the installed capture package files.** On LEGION, a copied wheel missing `dxcam/core/dxgi_duplicator.py` previously reported ready. The dependency audit and Python setup check now name the missing backend file before importing DXcam. The incomplete environment did not create a checkout link. The complete local environment registered and passed the DXcam and Qt checks. **78 focused tests and 26 subtests passed.** [DXcam package verification](../artifacts/dxcam-installed-wheel-audit-legion-20261123.json)

**2026-11-23 — native tool registration checks the position panel profile.** On LEGION, a copied bundle previously registered with its default profile missing. Registration now refuses the incomplete copy and uses `position-panel --check-profile` to validate profiles with current readers. A missing legacy profile and an invalid current profile were both refused, preserving the valid registration. The complete copied publish registered with an unavailable SDK path. The profile check opened no window and sent no input. The published-reader smoke and **1,958 .NET tests** passed. [Registration and profile results](../artifacts/native-panel-profile-registration-legion-20261123.json) · [.NET test log](../artifacts/native-panel-profile-dotnet-legion-20261123.log)

**2026-11-23 — WGC startup and bundle registration report missing runtime files.** On LEGION, a copied native tools bundle missing `Vortice.Direct3D11.dll` previously registered after all 35 offline self-checks passed. Registration and startup now name the missing dependency. A rejected copy preserved the last valid registration. The complete copied bundle registered without an SDK and passed WGC startup. **104 focused tests and 76 subtests passed.** [Copied bundle verification](../artifacts/wgc-direct3d-runtime-preflight-legion-20261123.json)

**2026-11-23 — Python setup can recover a copied checkout's broken junction.** On LEGION, a broken linked interpreter initially stopped the setup launcher before it could read the options. The launcher now falls back to a system Python. With `--replace-link`, it checked the local replacement and retargeted the checkout junction. Both environment directories and their checked file hashes remained intact. A simulated publication failure restored the old junction, and Waypoints, WGC, DXcam, Qt, Rerun and validation prerequisites passed after recovery. **80 focused tests and 50 subtests passed.** [Recovery results](../artifacts/python-link-recovery-legion-20261123.json)

**2026-11-23 — Python registration checks that the selected interpreters start.** On LEGION, a copied environment with its completion marker initially reported ready even though its base Python path was missing and the interpreter exited 103. Registration now refuses it before creating the checkout link. A verified local setup registered twice with all five interpreter hashes intact. Waypoints, WGC, DXcam, Qt, Rerun and validation prerequisites passed using the registered Python. The native tool bundle override also worked with a copied native tool registration. **73 focused tests and 44 subtests passed.** [Python registration verification](../artifacts/copied-python-registration-runtime-checks-legion-20261123.json)

**2026-11-23 — a copied checkout can select its local RiftWorld toolchain.** On LEGION, a registration copied from another host initially blocked explicit local paths. The explicit preflight and prepared-maps startup check now pass. The same checkout replayed the copied Watch archive and matched **50 Detour polygons and 30 route points**. Implicit selection still rejects the foreign registration, and its hash stayed intact. **126 focused tests and 49 subtests passed.** [Local toolchain override results](../artifacts/riftworld-copied-registration-local-override-legion-20261123.json)

**2026-11-23 — explicit local Workbridge settings work with a copied checkout.** On LEGION, the startup check previously stopped at the hostname in the copied registration even when all three local paths were supplied. The same overrides now reach the active **0.16.4-dev** catalog and report its three missing capture runners. An implicit lookup still rejects the copied registration, and its file hash stayed intact. **120 focused tests and 89 subtests passed.** [Workbridge override verification](../artifacts/workbridge-copied-client-local-override-legion-20261123.json)

**2026-11-23 — the full validation gate passed from a configured LEGION checkout.** At `7585805`, the pinned SDK and registered Python passed **1,958 .NET tests, 5,186 Python tests and 4,659 subtests**, with 100 Python skips. Restart fixtures now supply valid calibration vectors, the synthetic straight route uses stable arrival samples, and Documents fallback tests use isolated settings. A separate fresh checkout used its own local registrations to reproduce the 30-point retained Watch route and replay and re-export the six-waypoint saved route with the same geometry hash. Nine of ten startup checks passed. Workbridge capture still requires the three deployed runner files. [Full validation log](../artifacts/validation-legion-7585805.log) · [Fresh checkout results](../artifacts/fresh-checkout-registrations-legion-6c3921c.json)

**2026-11-23 — a checkout can remember a custom local RIFT AddOns directory.** On LEGION, `rr2-check-dependencies.cmd --register-addons-root` saved a relocated folder for the verified host. ReaderBridge, Telemetry and NPC Survey used it with the shell override cleared. An explicit override took precedence, a wrong host was rejected, and all **15 copied addon files** kept their original hashes. The fresh checkout still passed nine of ten startup checks. Workbridge capture remains blocked on the missing runners. **164 focused tests and 69 subtests passed.** [Addon registration and startup results](../artifacts/registered-physical-addons-legion-20261123.json)

**2026-11-23 — one command rebuilds and verifies a retained RiftWorld route.** On LEGION, `--replay-archive` restored the copied Watch ZIP at a **266-character Windows path** and rebuilt the source index and Detour mesh from a fresh RiftWorld checkout. It matched the recorded IDs, **50 polygons and 30 candidate points**. An incorrect ZIP hash and an edited expected point count both blocked verification. The saved-build archive still reproduced six adopted waypoints and two stops. All runs sent no input. **123 focused tests and 49 subtests passed.** [Retained and saved replay results](../artifacts/retained-watch-archive-replay-cli-legion-20261123.json)

**2026-11-23 — copied source indexes reuse warm RiftWorld geometry on LEGION.** A byte-identical Watch index in a new folder originally received a preparation receipt pointing to the old file and was rejected. Waypoints now caches receipts by the source file's path and hash and the local storage paths. The copied index produced the original **30-point candidate** using warm scene, patch and Detour caches. A repeat reused its preparation receipt, including with RiftWorld's default dependency layout. The original index still produced the same route, and its existing RiftWorld receipt kept the same hash. All runs sent no input. **122 focused tests and 46 subtests passed.** [Cache portability results](../artifacts/retained-watch-preparation-cache-portability-legion-20261123.json)

**2026-11-23 — RR2 prepares routes from a retained RiftWorld source archive.** On LEGION, a copied Watch ZIP restored and rebuilt its source index. The earlier RR2 version rejected RiftWorld's retained-scene handoff after preparation. With the new handoff support and the archived endpoint snap limits, a cold run matched the source index, request, preparation, patch, Detour build and **30-point candidate** from the original. RiftWorld's destination receipt validation passed. A zero-snap query returned `unavailable`. Both runs sent no input. **114 focused tests and 46 subtests passed.** [Cold replay and snap-limit results](../artifacts/retained-watch-prepared-map-legion-20261123.json)

**2026-11-23 — saved Waypoints plans can export a verified destination archive.** On LEGION, the exporter packaged the saved Watch map and adoption evidence, then replayed it before publication. An independent copy reproduced the same candidate and full route geometry with a separate pinned RiftAssetDumper checkout. The restored plan retained its native context and exported again without a context override. An edited context and a changed waypoint each blocked publication. All checks sent no input. **112 focused tests and 46 subtests passed.** [Export and replay results](../artifacts/watch-waypoints-exported-legion-20261123/verification.json)

**2026-11-23 — one command restores and verifies the Watch archive.** On LEGION, `waypoint_destination_plan.py --replay-archive` reproduced the saved Detour candidate, six waypoints and two stops from a copied archive at a **268-character Windows path**. The ordinary RiftWorld restore failed at a long path. The replay passed with the Windows long-path setting disabled and sent no input. A wrong ZIP checksum, edited catalog and mismatched expected result all returned exit 2. **110 focused tests and 46 subtests passed.** [Archive command verification](../artifacts/watch-waypoints-archive-legion-20261123/cli-verification.json)

**2026-11-23 — the verified Watch Waypoints route has a portable archive.** On LEGION, a 16-file ZIP retained the full derived patch, saved Detour build, destination and original adoption evidence. RiftWorld refused a loose patch and a wrong archive checksum. A copied ZIP restored and replayed with a separate pinned RiftAssetDumper checkout, reproducing the candidate, six waypoints and two stops. Running the documented commands with the registered toolchain reproduced the same result. The source hashes stayed intact and neither replay sent input. [Archive and handoff](workflows/physical-waypoints.md#replay-the-verified-watch-route-from-a-copied-archive) · [Verification](../artifacts/watch-waypoints-archive-legion-20261123/verification.json)

**2026-11-23 — Waypoints startup checks the reader's movement commands.** On LEGION, the audit now reports missing `move-key` and `follow-route` for a facing-only reader fixture. It accepted the previous full reader through argument validation without a target. A fresh registered publish advertised both commands, passed the WGC self-check, and verified Waypoints on PID 424 without input. Nine of ten startup checks passed. **1,513 native tests, 210 Python tests, and 312 subtests passed.** [Reader and startup results](../artifacts/waypoints-movement-reader-capabilities-legion-20261123.json)

**2026-11-23 — Waypoints checks movement vectors during calibration startup.** On LEGION, the dependency audit previously accepted a same-host standalone basis with a missing velocity. It now refuses that file before selecting RIFT. A valid standalone copy and the installed bundle both passed. The incomplete folder still reported its missing measurements, and the retained AMD-DESKTOP basis was refused on LEGION. Waypoints verified the installed calibration against PID 424 without sending input. **130 focused tests and 185 subtests passed.** [Calibration readiness comparison](../artifacts/waypoints-calibration-vector-check-legion-20261123.json)

**2026-11-23 — the prepared-map audit checks fresh area support.** On LEGION, RiftWorld `5ba0c71` loaded Java and verified the saved Watch Detour build, but lacked the APIs for fresh preparation and receipt validation. The general check now reports `area-preparation` blocked, and the old checkout was refused before creating cache files. The registered current RiftWorld passed and reproduced the verified synthetic route candidate. The main checkout still passed nine of ten startup checks. **96 focused tests and 37 subtests passed.** [Legacy and current toolchain results](../artifacts/fresh-map-preparation-capability-legion-20261123.json)

**2026-11-23 — the full portability validation passed with the registered local dependencies.** A clean LEGION checkout of `d5efb6d` used the registered Python validation environment and .NET SDK 10.0.302. The gate passed **1,957 .NET tests, 5,175 Python tests, and 4,645 subtests**, with **100 Python skips**. It also passed the locked restore, formatting, Lua/C# contracts, native publish and deterministic replay checks. [Full validation log](../artifacts/validation-legion-d5efb6d.log)

**2026-11-23 — the observer launcher uses the checkout's prepared Python.** On LEGION, the PATH interpreter lacked Pillow. From outside a relocated checkout, `rr2-observe.cmd` used registered Python and passed the WGC readiness check, including **35 probe self-checks**. The main checkout then registered Python and the map toolchain and published its own native bundle. With no tool overrides, it passed nine of ten startup checks, Waypoints verified PID 424, and the retained Watch replay reproduced the same candidate. Workbridge capture remains blocked on its missing runners. These checks sent no input. **93 focused tests and 79 subtests passed.** [Observer launch comparison](../artifacts/observer-launcher-portable-python-legion-20261123.json) · [Main checkout readiness](../artifacts/main-checkout-portability-after-legion-20261123.json) · [Watch replay](../artifacts/main-checkout-watch-replay-legion-20261123.json)

**2026-11-23 — RR2 can reuse a verified local Workbridge client.** On LEGION, the main and relocated checkouts registered a compatible `0.16.4-dev` CLI and Node.js 24.20.0 for the active deployment. With overrides cleared, read-only catalog discovery passed. A mismatched CLI left the saved client intact. The relocated checkout passed nine of ten startup checks. Workbridge capture still requires three runner files in the active deployment. **172 focused tests and 110 subtests passed.** [Registration and startup results](../artifacts/workbridge-registered-client-legion-20261123.json)

**2026-11-23 — fresh map preparation uses the registered local toolchain.** On LEGION, a relocated checkout with its tool overrides cleared built and queried a synthetic source-bound area using the registered RiftAssetDumper checkout and JDK. A second run copied the cached build into the new plan after the old upstream path became unavailable. Both runs verified the same Detour build and route candidate. The cache hash stayed intact and both runs sent no input. **95 focused tests and 37 subtests passed.** [Cold build and warm replay](../artifacts/fresh-map-registered-upstream-legion-20261123.json)

**2026-11-23 — prepared maps can reuse a registered local toolchain.** On LEGION, a relocated checkout registered RiftWorld, Python, a separate pinned RiftAssetDumper checkout, and a copied JDK. With tool overrides cleared, it verified the retained build and reproduced the same Watch Detour candidate. The complete checkout with registered Python, native tools and maps plus installed calibration passed **nine of ten dependency checks**. Workbridge capture remained blocked. **94 focused tests and 37 subtests passed.** [Toolchain registration and Watch replay](../artifacts/registered-prepared-map-toolchain-legion-20261123.json) · [Complete checkout preflight](../artifacts/fully-configured-checkout-preflight-legion-20261123.json)

**2026-11-23 — full validation passed with the complete checkout setup.** A clean LEGION checkout of `8aca1cb` used registered Python, registered native tools, and an installed calibration. The gate passed **1,957 .NET tests, 5,168 Python tests and 4,645 subtests**, with **100 Python skips**. The same checkout's doctor verified the registered reader and calibration against PID 424 without input. The active Workbridge capture runners remain missing. All **3,217 files** in the pending same-version repair passed manifest verification. [Validation log](../artifacts/validation-legion-8aca1cb.log) · [Configured startup](../artifacts/waypoints-configured-startup-legion-8aca1cb.json) · [Repair verification](../artifacts/workbridge-repair-sealed-payload-recheck-legion-20261123.json)

**2026-11-23 — Waypoints doctor reports invalid calibration separately from reader and Tcl checks.** On LEGION, a relative calibration override and missing reader both appeared in the same result. With RIFT running, doctor verified the window and skipped pose acquisition. The registered defaults passed after clearing the overrides. **108 focused tests and 178 subtests passed.** [Before and after results](../artifacts/waypoints-doctor-independent-calibration-check-legion-20261123.json)

**2026-11-23 — a clean checkout can install a verified local Waypoints calibration.** On LEGION, the checkout registered Python and the native tools, then `--install-bundle` copied **13 byte-matching files** into the host's default calibration folder. With the corresponding environment overrides cleared, Waypoints and its local doctor verified build 1179, PID 424, without input. The dependency audit passed nine of ten checks. Workbridge capture remained blocked. **58 focused tests and 12 subtests passed.** [Checkout setup results](../artifacts/waypoints-complete-checkout-setup-legion-20261123.json) · [Dependency results](../artifacts/waypoints-complete-setup-dependencies-legion-20261123.json)

**2026-11-23 — a checkout can remember its published native tools.** On LEGION, `-RegisterBundle` selected a copied bundle with an unavailable SDK path, and `-UseForCheckout` selected a fresh publish. An incomplete bundle left the prior selection intact. With native-tool overrides cleared, Waypoints reported ready on PID 424 without input and WGC passed **35 offline self-checks**. Nine of ten dependency checks passed. Workbridge capture remained blocked. **153 focused tests and 148 subtests passed** with the registered bundle present. [Registration and startup results](../artifacts/registered-native-bundles-legion-20261123.json) · [Dependency results](../artifacts/registered-native-bundle-dependencies-legion-20261123.json)

**2026-11-23 — full validation passed from a clean LEGION checkout with registered Python.** At `bc242c8`, validation selected the registered interpreter and .NET SDK 10.0.302 and passed **1,957 .NET tests, 5,163 Python tests and 4,643 subtests**, with **100 Python skips**. The checkout passed nine of ten physical dependency checks using the published native reader and the installed addons. Workbridge capture remained blocked. The retained Watch map also reproduced the same Detour candidate and preserved the source build. [Full validation log](../artifacts/validation-legion-bc242c8.log) · [Dependency results](../artifacts/physical-preflight-registered-python-legion-bc242c8.json) · [Watch map replay](../artifacts/prepared-map-registered-python-legion-bc242c8.json)

**2026-11-23 — a clean checkout confirmed live target levels with its registered Python and freshly published reader.** On LEGION, both passive Telemetry windows confirmed exact unit `u800000009A0644FF`, level **14**, on build 1179, PID 424. Replay from copied evidence verified **86 distinct frames**. The retained ReaderBridge seed found no packets. Bounded `--auto-map` rediscovery on the same process found two advancing generations and replayed Tira Marlas, level **14**, by name. No input was sent. [Acquisition results](../artifacts/registered-python-live-read-legion-bc242c8.json) · [Rediscovery and replay results](../artifacts/registered-python-live-replay-legion-bc242c8.json)

**2026-11-23 — ApiAtlas comparison accepts relocated sources and exports without Git.** On LEGION, the normal read-only command matched nine synthetic files from each of a sibling source checkout, a configured untracked copy, and an explicit copy with Git off `PATH`. The tracked source recorded its own revision. The copies omitted the revision, and the installed fixture hashes stayed intact. The conventional local ApiAtlas source checkout remains absent, so the installed addon comparison remains unverified. **45 focused tests and three subtests passed.** [Portable comparison results](../artifacts/apiatlas-portable-source-legion-20261123.json)

**2026-11-23 — a deeply nested checkout can register Python installed at a shorter path.** On LEGION, `rr2-setup-python.cmd --use-existing` linked a completed local setup into the checkout, and a second registration preserved the junction and interpreter hashes. With interpreter overrides cleared, Waypoints, WGC, DXcam, Qt, Rerun, and validation prerequisites used the registered setup. The pinned Waypoints check reported ready on PID 424 without input. **86 focused tests and 38 subtests passed.** [Registration and workflow results](../artifacts/checkout-python-registration-legion-20261123.json)

**2026-11-23 — a fresh checkout discovers its completed Python setup from a new shell.** On LEGION, `rr2-setup-python.cmd` created all four environments under `.local/physical-python` using `py.exe`. With the interpreter overrides cleared, Waypoints reported ready on PID 424 without input, the WGC, Qt, DXcam and Rerun checks selected the prepared interpreters, and validation selected the prepared Python and SDK 10.0.302. Nine of ten startup checks passed. Workbridge capture remained blocked. **85 focused tests and 38 subtests passed** in the prepared checkout. [Setup results](../artifacts/checkout-local-python-setup-legion-20261123.json) · [Workflow checks](../artifacts/checkout-local-python-workflows-legion-20261123.json)

**2026-11-23 — a copied WGC probe can resolve the calling checkout's artifacts directory.** The probe validates the output path against its owning checkout. LEGION verified all **289 copied bundle files**, passed **35 WGC self-checks**, and pinned build 1179, PID 424, with read-only window inspection. The startup check refused the previous external probe and accepted the new one. **106 focused tests and 66 subtests passed.** No frame was captured. [Dependency results](../artifacts/wgc-relocated-output-dependencies-legion-20261123.json) · [Window inspection](../artifacts/wgc-relocated-probe-inspect-legion-20261123.json)

**2026-11-23 — full validation passed using Python created by local setup.** On LEGION, `rr2-setup-python.cmd --extra validation` used `py.exe` to create the test environment outside the checkout. A clean checkout of `ba1c52a` used that environment and .NET SDK 10.0.302. The full gate passed **1,957 .NET tests, 5,155 Python tests and 4,643 subtests**, with **100 Python skips**. [Setup results](../artifacts/validation-python-setup-legion-20261123.json) · [Prerequisite check](../artifacts/validation-python-prerequisites-legion-20261123.log) · [Full validation log](../artifacts/validation-legion-ba1c52a.log)

**2026-11-23 — Waypoints accepted a fresh Python, copied tools, and copied LEGION calibration.** `Waypoints.cmd --check` and the local doctor reported ready for build 1179, PID 424, with the same process epoch and matching local calibration. The clean checkout also accepted the separately copied 13-file calibration, passed nine of ten dependency checks, and reproduced three projection points in each synthetic legacy scene with verified Rerun output. Workbridge capture remained blocked. These checks sent no input. [Relocated launcher check](../artifacts/waypoints-check-relocated-calibration-legion-20261123.json) · [Doctor check](../artifacts/waypoints-doctor-fresh-python-legion-20261123.json) · [Dependency results](../artifacts/physical-preflight-fresh-checkout-legion-ba1c52a.json) · [Offline scene results](../artifacts/scene-replay-fresh-python-legion-ba1c52a.json)

**2026-11-23 — a fresh local Python setup can prepare the physical workflows.** On LEGION, `rr2-setup-python.cmd` used `py.exe` and created fresh Waypoints/WGC, Qt/DXcam, and Rerun environments from the pinned requirements. With those environments, copied native tools and addons, and the relocated map dependency, **nine of ten startup checks passed**. Workbridge capture remained blocked. **13 focused tests and six subtests passed.** [Python setup](workflows/development.md#prepare-local-physical-python-environments) · [Full startup results](../artifacts/physical-preflight-fresh-python-legion-20261123.json)

**2026-11-23 — prepared maps accept a separate local RiftAssetDumper checkout.** On LEGION, `RR2_RIFTWORLD_UPSTREAM` selected a pinned checkout in a different folder for both the shared preflight and the saved Watch destination. The planner reproduced the same four-point Detour candidate and preserved the retained build. An unavailable setting was refused, and the explicit option took precedence. **102 focused tests and 50 subtests passed.** [Prepared-map setup](workflows/physical-waypoints.md#prepared-map-destinations) · [LEGION replay proof](../artifacts/prepared-map-configured-upstream-legion-20261123.json)

**2026-11-23 — one bundle root selects the published native reader and WGC probe.** On LEGION, `RR2_PHYSICAL_TOOLS_ROOT` selected both copied executables from outside the checkout. Nine of ten startup checks passed. Both tools refused a relative bundle root. **151 focused tests and 158 subtests passed.** [Bundle setup](workflows/development.md#publish-both-physical-tools-for-local-use) · [Startup results](../artifacts/physical-preflight-single-bundle-legion-20261123.json)

**2026-11-23 — the verified 0.16.4-dev Workbridge CLI reached the active LEGION catalog.** The default CLI reported a runtime mismatch. Pointing `RR2_WORKBRIDGE_CLI_ROOT` at the verified release payload returned the active **0.16.4-dev** catalog. The deployment still lacked all three capture runners. Both checks were read-only and attempted no capture. [Catalog comparison](../artifacts/workbridge-matching-cli-legion-20261123.json)

**2026-11-23 — clean-checkout validation passed on LEGION at `65287ab`.** The full gate passed **1,957 .NET tests, 5,145 Python tests and 4,643 subtests**, with **100 Python skips**. From outside the checkout, cold replay verified the copied ReaderBridge and Telemetry target evidence and regenerated projections for both legacy scene fixtures. The later `cbec189` series replay also passed cold, plus **104 focused tests and 63 subtests**, with four skips. [Full validation log](../artifacts/validation-legion-65287ab.log) · [Cold replay results](../artifacts/cold-workflow-replay-legion-20261123.json)

**2026-11-23 — Telemetry target series retain exact-ID level checks and replay from one result file.** On LEGION, both native brackets and **12 advancing Lua frames** across two passive windows agreed on `u800000009A0644FF`, level **14**. The copied series replay verified each original window by hash. An older no-target series also replayed through `--series`. **104 focused tests and 63 subtests passed, with four skips.** [Level series replay](../artifacts/telemetry-target-level-series-legion-60627702/independent-exact-level-series.json) · [Capture and replay commands](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-23 — ReaderBridge preflight checks the installed addon as well as the native reader.** LEGION verified the startup manifest and Lua file against the decoder's 0.3.2 reference. A copied local variant reported a different hash, and a copied installation without its startup manifest reported it missing. With a copied AddOns root and published tools, **nine of ten checks passed**. Workbridge capture remained blocked. **84 focused tests and 51 subtests passed.** [Addon check results](../artifacts/readerbridge-addon-dependencies-legion-20261123.json) · [Full startup results](../artifacts/physical-preflight-with-readerbridge-addon-legion-20261123.json)

**2026-11-23 — Telemetry confirmed the selected target ID and level on LEGION.** Both native reads and all four advancing Lua frames matched `u800000009A0644FF`, Tira Marlas, level **14**, on build 1179, PID 424. Offline replay used the copied capture and compared the stable native entity, exact Lua ID and level. **133 focused tests and 92 subtests passed, with six skips.** [Exact-ID level replay](../artifacts/telemetry-exact-target-level-legion-c1f1c6be/independent-exact-level-replay.json) · [Capture and replay commands](reference/physical-native-nearby-units-2026-11-21.md#numeric-level-candidates)

**2026-11-23 — ReaderBridge and native reads agreed on Tira Marlas, level 14, on LEGION.** Build 1179, PID 424 published two advancing Lua target generations. The native name and level endpoints surrounded both packets and retained the same unit and entity. The copied bundle replayed with matching names and levels. The Lua target packet leaves the unit ID unavailable. No input was sent. **64 focused tests and 105 subtests passed, with one skip.** [Target-level replay](../artifacts/readerbridge-target-auto-legion-e7944567/independent-target-replay.json) · [Capture and replay commands](reference/physical-native-nearby-units-2026-11-21.md#numeric-level-candidates)

**2026-11-23 — copied legacy Waypoints scenes can regenerate projections and Rerun recordings.** On LEGION, the `--saved-view` commands replayed WGC and DXcam fixtures whose recorded Windows drive was unavailable. Each replay reproduced three projected points, verified its Rerun recording, and left all ten source files byte-for-byte intact. Changed receipts and substituted source paths were refused. [Replay commands](workflows/physical-world-screen.md) · [LEGION replay results](../artifacts/legacy-scene-replay-legion-20261123.json)

**2026-11-23 — copied legacy Waypoints scenes open their saved assets.** On LEGION, fixtures using an unavailable Windows drive as the recorded origin resolved the copied projection PNG and Rerun recording. The GUI fixture opened the copied paths only after the corresponding commands. The synthetic WGC and DXcam copies both passed `rerun rrd verify`. **165 focused tests and 227 subtests passed.** [Saved scene workflow](workflows/physical-world-screen.md)

**2026-11-23 — one publish command produces the native reader and WGC probe.** On LEGION, both tools published from a fresh checkout using the pinned SDK. A copied publish in a path with spaces passed five startup checks, all **31 WGC self-checks**, and a synthetic native-reader smoke test. The copied WGC runtime configuration lists the bundled Desktop Runtime. [Publish command](workflows/development.md#publish-both-physical-tools-for-local-use) · [Publish and copy results](../artifacts/physical-tools-publish-legion-20261123.json)

**2026-11-23 — fresh-checkout validation passed on LEGION.** The full gate at `98a6404` passed **1,957 .NET tests and 5,131 Python tests**, with **4,635 subtests and 100 skips**. The launcher at `7e311ca` used the reader published by that gate and returned all ten workflow results from outside the checkout. Prepared Python passed nine checks. Plain Python passed eight and identified the extra Pillow dependency for WGC. Workbridge capture reported the missing runner files and CLI/service version mismatch in both runs. [Full validation log](../artifacts/validation-legion-98a6404.log) · [Startup audit for both Python environments](../artifacts/physical-workflow-launcher-legion-7e311ca.json)

**2026-11-23 — optional view preflight works with a plain caller Python.** On LEGION, a Python without Pillow checked the configured DXcam, Qt and Rerun environments from outside the checkout. Selecting the plain Python for DXcam returned its missing package list while Qt and Rerun still passed. **78 focused tests and 21 subtests passed.** [Separate-interpreter preflight](../artifacts/physical-preflight-bare-python-legion-20261123.json)

**2026-11-23 — the physical preflight shares the Waypoints Python launcher selection.** On LEGION, `rr2-check-dependencies.cmd` passed the prepared-maps check from outside the checkout with only `py.exe` available for Python on `PATH`. With Git omitted, the check identified the executable needed to verify the pinned RiftAssetDumper revision. [Startup commands](workflows/development.md#reuse-local-tools-from-a-fresh-checkout) · [Launcher preflight](../artifacts/physical-preflight-py-launcher-legion-20261123.json)

**2026-11-23 — physical addon checks accept a shared AddOns root.** On LEGION, the NPC survey and Telemetry preflight both passed with `RR2_RIFT_ADDONS_ROOT` pointing to copies of the installed files in a different directory with spaces. Both refused a relative override. **134 focused tests and 59 subtests passed.** [Addon setup](workflows/addon-sync.md#check-the-local-windows-installation) · [Copied addon preflight](../artifacts/physical-custom-addon-root-legion-20261123.json)

**2026-11-23 — physical workflow startup checks run from one host-verified command.** Running outside the checkout on LEGION passed nine of ten checks. Workbridge capture reported three missing runner files and a CLI/service version mismatch. A WGC and prepared-maps subset passed, and a different requested host was refused before any checks ran. [Portable setup](workflows/development.md#reuse-local-tools-from-a-fresh-checkout) · [LEGION preflight](../artifacts/physical-workflow-preflight-legion-20261123.json)

**2026-11-23 — the Workbridge preflight now reports missing runners and catalog failures together.** On LEGION, the active deployment still lacks three capture modules. Its CLI expects **0.16.5-dev**, and the running service reports **0.16.4-dev**. The check discovered the version mismatch without invoking WinApp or selecting RIFT. **75 focused tests and 68 subtests passed.** [Current Workbridge dependency report](../artifacts/workbridge-active-blockers-legion-20261123.json)

**2026-11-23 — full validation passed from a fresh LEGION checkout at `5280ee1`.** The gate passed **1,957 .NET tests, 5,121 Python tests, and 4,628 subtests**, with **100 Python skips**. Startup checks from outside the checkout passed for Waypoints, WGC, DXcam, Qt, Rerun, ReaderBridge, NPC survey, Telemetry and prepared maps. Workbridge capture still reports three missing deployment files. From the clean checkout, offline replay verified ReaderBridge player level 45, 12 NPC plan IDs, and the relocated Watch route's six waypoints and two stops. [Validation log](../artifacts/validation-legion-5280ee1.log) · [Dependency results](../artifacts/physical-dependencies-legion-5280ee1.json) · [Portable replays](../artifacts/portable-workflow-replay-legion-5280ee1.json)

**2026-11-23 — prepared maps can check their local navigation dependencies before planning.** From outside the checkout on LEGION, the configured RiftWorld Python started **Java 21.0.13** through **JPype 1.7.1**, verified the pinned Recast and Detour JARs, and loaded both Java classes. RR2's validation Python reported that JPype was missing. A saved build with an unavailable producer checkout passed when the check used the local pinned dependencies. The retained build stayed intact. **102 focused tests and 50 subtests passed.** [Dependency report](../artifacts/prepared-map-dependencies-legion-20261123.json)

**2026-11-23 — ReaderBridge capture retains a replayable player-level bracket.** The offline replay command accepted the original copied LEGION evidence and a new copied capture from build 1179, PID 424. The new 32 MiB scout retained Lua sequences **5642** and **5644**. Both Lua packets and both native samples returned player level **45**. Replay verifies the packet bytes, matching player records and native source hashes. **60 focused tests and 52 subtests passed, with one skip.** [Standalone replay proof](../artifacts/readerbridge-replay-legion-wide-736cbfee/independent-replay.json)

**2026-11-23 — native and ReaderBridge Lua agreed on player level 45 on LEGION.** The published reader on build 1179, PID 424, bracketed two advancing ReaderBridge generations with native player reads. The bounded `--auto-map` mode found the current scope without a saved scout. Capture selected packets with matching player records and skipped malformed records. Replay verified **48 copied files**, both packet sequences and timestamps, both player records, and both native reads. Both Lua packets showed no target. **59 focused tests and 50 subtests passed, with one skip.** The run sent no input. [Independent level replay](../artifacts/readerbridge-v3-current-epoch-legion-p424-2ee4e41b/independent-level-replay.json)

**2026-11-23 — NPC capture can read the verified bind plan directly.** On LEGION, preparation for PID 424 verified the addon files and produced 12 IDs with native numeric level candidates. A copy in a different directory replayed those inputs and reached the reader dependency check with `--bind-plan`. Capture refused the missing reader before scanning. An older copied plan was refused after its deadline. The plan also pins the player key before scanning. **69 focused tests and 23 subtests passed.** No in-game bind or Lua capture was performed. [Plan verification](../artifacts/npc-bind-plan-reader-legion-78d13e80/plan-verification.json)

**2026-11-23 — native levels and advancing Telemetry replayed on a new LEGION process epoch.** Build 1179, PID **424**, returned **12 nearby position candidates**, including **10 named units with numeric level candidates** and one additional unnamed numeric level candidate. Both selected-target endpoints returned no selection. Two passive Telemetry windows independently replayed from **191 copied files**, yielding **100 distinct frames**, **13 missing sequences**, and zero observed A–B–A cycles. The replayer refused to combine PID 424 with the prior PID 31684 epoch. The process identity still matched after capture. No input was sent. [Native replay](../artifacts/physical-legion-p424-f27f0e44/independent-native-replay.json) · [Telemetry replay](../artifacts/physical-legion-p424-f27f0e44/independent-telemetry-replay.json) · [Cross-epoch refusal](../artifacts/physical-legion-p424-f27f0e44/independent-cross-epoch-refusal.json)

**2026-11-23 — prepared-map planning reuses a saved Detour build with local dependencies.** On LEGION, a copied Watch build with an unavailable producer path failed its first query. With `--riftworld-upstream`, the verified copy kept the original build ID, reproduced all four Detour points, and covered the destination with the same six adopted waypoints and two stops. The retained build stayed intact and the replay sent no input. **100 focused tests and 50 subtests passed.** [Relocation proof](../artifacts/watch-detour-relocated-legion-20261123.json) · [Prepared-map workflow](workflows/physical-waypoints.md#prepared-map-destinations)

**2026-11-23 — full validation passed from a fresh LEGION checkout at `86a9aca`.** The gate passed **1,957 .NET tests, 5,112 Python tests, and 4,626 subtests**, with **100 Python skips**. The newly published reader passed the Waypoints, WGC, DXcam, ReaderBridge, NPC survey, and Telemetry startup checks from outside the checkout. Local Qt and Rerun also passed their startup checks. Workbridge still reports three missing capture files. [Full validation log](../artifacts/validation-legion-86a9aca.log) · [Dependency results](../artifacts/physical-dependencies-legion-86a9aca.json)

**2026-11-23 — Open 3D view reports an unavailable Rerun viewer before launching it.** The default installed launcher and configured Python both passed the version check on LEGION. The validation Python reported its missing Rerun module. The Rerun verifier accepted the saved recording after it was copied to a path with spaces. **87 focused tests and 43 subtests passed.** The check opened no viewer window. [Save view and Rerun setup](workflows/physical-world-screen.md)

**2026-11-23 — Save view checks DXcam startup before requesting focus.** The desktop path uses the same published reader for focus and the native bracket. On LEGION, dependency-only mode passed from outside the checkout with DXcam 0.3.0 and a reader path containing spaces. The validation Python reported missing DXcam and comtypes. The check also refused a missing reader and a foreign hostname. **89 focused tests and 44 subtests passed.** The verification used no real window. [Save view dependencies](workflows/physical-world-screen.md#physical-world-to-screen-markers)

**2026-11-23 — ApiAtlas hash comparison defaults to the verified local Windows host.** On LEGION, the metadata inventory found nine installed code files through the configured Documents folder. Copied fixtures verified nine matching hashes, one changed Lua file, a missing directory and a foreign-host refusal. The hash helper uses .NET SHA-256 and works when the PowerShell `Get-FileHash` cmdlet is unavailable. The conventional ApiAtlas source checkout was absent on LEGION, so installed source parity remains unverified. [Local comparison workflow](workflows/addon-sync.md#compare-installed-apiatlas-code)

**2026-11-23 — the Workbridge repair passed an isolated replacement and rollback rehearsal on LEGION.** The copied installation reproduced the live CLI version mismatch and three missing capture files. The candidate passed the CLI and RR2 dependency checks after all **2,872 runtime files** were verified. Restoring all **2,865 baseline files** reproduced the original failures. A synthetic WinApp fixture returned a verified PNG, and a repeat request replayed it without another backend capture. The live installation still has the mismatch and missing files. The release receipt remains pending. [Replacement and rollback](../artifacts/workbridge-0164-runtime-rehearsal-legion-20261123.json) · [Synthetic capture](../artifacts/workbridge-0164-synthetic-capture-legion-20261123.json)

**2026-11-23 — a same-version Workbridge repair candidate passed release validation on LEGION.** The isolated `0.16.4-dev` source at `88cbe7e` passed **1,139 serial tests**, with three skips, and all **42 updater tests**. Its startup fixture supplies the expected local hostname. A short temporary path kept updater fixtures within Windows PowerShell's path limit. The independent check verified **3,217 manifest files** and matched six compiled modules to the active build byte for byte. The candidate retains `validated.pending.json`. The running owner is **0.16.4-dev**, its package metadata says **0.16.5-dev**, and six desktop runtime files plus the manifest are missing. [Release log](../artifacts/workbridge-0164-repair-legion-retry-20261123.log) · [Candidate and active-install verification](../artifacts/workbridge-0164-repair-proof-legion-20261123.json)

**2026-11-23 — full validation passed on LEGION from a fresh checkout at `5888d48`.** The configured SDK and Python completed **1,957 .NET tests, 5,103 Python tests and 4,626 Python subtests**, with **100 Python skips**. The newly published reader, copied self-contained WGC probe, and host-local Waypoints calibration passed the startup checks from outside the checkout. ReaderBridge, NPC survey and Telemetry also passed. Workbridge capture reported three missing deployment files. [Full validation log](../artifacts/validation-legion-5888d48.log) · [Dependency results](../artifacts/physical-dependencies-legion-5888d48.json)

**2026-11-23 — NPC survey preparation accepts the standalone addon and the Casting fallback.** The dependency check verified LEGION's installed Casting configuration and a copied standalone addon with the same survey Lua SHA-256. Automatic discovery refuses two configured survey loaders. An older copied bind plan replayed with its retained bytes and **10 native level candidates**. The base RiftReader2 addon check reported four line-ending-only differences and no installed file changes. **91 focused tests and 18 subtests passed.** [Survey dependency checks](../artifacts/npc-survey-addon-layouts-legion-20261123.json) · [Base addon comparison](../artifacts/addon-sync/20261123T135347Z-4e623240/pc-result.json)

**2026-11-23 — a self-contained WGC publish runs without a registered .NET runtime.** LEGION published from a fresh checkout at `2d0ead6` with a locked restore and verified all **282** files after copying the folder. With `dotnet` absent from PATH and the runtime overrides cleared, the copied probe passed **31 self-checks** and the WGC dependency check from outside the checkout. The framework-dependent probe reported `gpu-probe-dotnet-runtime-unavailable` under the same setup. No window was captured. [Publish instructions](../tools/physical-wgc-probe/README.md#publish-with-the-runtime-included) · [LEGION verification](../artifacts/wgc-self-contained-legion-20261123.json)

**2026-11-23 — the configured .NET SDK works for native reader and WGC publishing.** From a fresh LEGION checkout with `dotnet` absent from PATH, `RIFTREADER2_DOTNET` selected SDK **10.0.302** and both tools published. The native reader passed its synthetic smoke test. WGC preflight distinguished a missing runtime from an incomplete published folder. With `DOTNET_ROOT_X64` pointing to the private Desktop Runtime, the full WGC bundle passed **31 self-checks** from outside the checkout. **104 focused tests and 81 subtests passed.** [Publish log](../artifacts/publish-legion-b3f614e.log) · [Runtime dependency checks](../artifacts/wgc-runtime-dependencies-legion-20261123.json)

**2026-11-23 — RR2 checks WinApp in the Workbridge owner's environment.** An isolated LEGION owner built from Workbridge commit `1271efc` returned WinApp **0.7.1** even when the calling shell pointed to a missing executable. Reversing those settings made the RR2 preflight return exit 2 with `WINAPP_NOT_INSTALLED`. Neither run listed windows or attempted capture. The active deployment still lacks the three Workbridge capture files. **96 RR2 focused tests and 78 subtests passed.** Workbridge portable validation accounted for **1,515 passes and four skips** across the parallel and isolated reruns. [Service dependency proof](../artifacts/workbridge-winapp-service-legion-20261123.json) · [Workbridge rerun](../artifacts/workbridge-winapp-portable-legion-completion-20261123.log)

**2026-11-23 — the Workbridge capture preflight checks its shared admission module.** Both the startup check and capture refuse a deployment missing `dist/desktop-turn-admission.mjs` before selecting a game process. On LEGION, the read-only check reported that module and both entry scripts missing. The separate WGC dependency check passed all 31 probe self-checks and confirmed Pillow and the native facing reader. **95 focused tests and 75 subtests passed.** [Workbridge dependency report](../artifacts/workbridge-capture-dependencies-legion-20261123.json)

**2026-11-23 — full validation passed from a fresh LEGION checkout at `6c21976`.** The checkout path contained spaces. The pinned .NET SDK and configured Python passed **1,957 .NET tests, 5,095 Python tests, and 4,620 Python subtests**, with **100 Python skips**. The new published reader passed the Waypoints, WGC, ReaderBridge, NPC survey, and Telemetry dependency checks from outside the checkout. All five local nearby reports replayed, including two without level data. The active Workbridge backend still reports two missing capture runners. [Validation log](../artifacts/validation-legion-6c21976.log)

**2026-11-23 — nearby native level evidence can be replayed offline.** On LEGION, a bounded build-1179 scan of PID 31684 found **11 nearby position candidates within 35 units**, including **10 named units with numeric level candidates**. `physical_nearby_units.py --replay-report` reproduced the counts from the original report and three native sources copied to a separate folder with spaces. It refused an incorrect report digest. Both endpoints of the separate selected-target profile had no selection, and that profile also replayed. The probes sent no input. **85 focused tests and 46 subtests passed**, with one skip. [Nearby replay](../artifacts/native-level-passive-legion-p31684-20261123/nearby-replay.json) · [Selected-target profile](../artifacts/native-level-passive-legion-p31684-20261123/selected-profile/profile.json)

**2026-11-23 07:38 EST — a passive Telemetry series verified an advancing publisher on LEGION.** The published reader at `92c6a72` pinned physical build 1179, PID **31684**, start ticks `639310312490361378`. Both windows returned advancing frames and agreeing native/Lua zone candidates. Independent replay verified 197 copied source files from a separate path with spaces and reproduced **106 distinct frames**, **25 missing sequences**, and zero observed A–B–A cycles. The follow-up identity check found the same process epoch. The run sent no input. [Capture](../artifacts/telemetry-passive-legion-p31684-20261123/result.json) · [Independent replay](../artifacts/telemetry-passive-legion-p31684-20261123/independent-replay.json)

**2026-11-23 — full validation passed from a fresh LEGION checkout at `92c6a72`.** The checkout path contained spaces and started without local settings or a local Python environment. Using the Python configured for Waypoints, the gate passed **1,957 .NET tests, 5,093 Python tests, and 4,620 Python subtests**, with **100 Python skips**. The published reader passed the Waypoints, WGC, ReaderBridge, NPC survey, and Telemetry dependency checks from outside the checkout. The copied Telemetry series replay reproduced 75 distinct source-verified frames and zero observed A–B–A cycles. The Workbridge capture check still reported two missing deployed runners. [Validation log](../artifacts/validation-legion-92c6a72.log) · [Telemetry replay](../artifacts/telemetry-replay-legion-92c6a72.json)

**2026-11-23 — Telemetry startup checks include installed addon files.** On LEGION, the target-series preflight found all three files under the registered Windows Documents folder and verified both native commands. A missing custom addon folder was reported separately from a healthy reader, and a foreign hostname was refused before addon inspection. **90 focused tests and 51 subtests passed**, with two skips. The live publisher remains unverified. [Telemetry setup](workflows/development.md#read-native-telemetry)

**2026-11-23 — Waypoints doctor reports reader failures alongside the other local checks.** On LEGION, running from outside the checkout with an invalid relative reader path now returned exit 2 and still verified Tcl and the local calibration. A missing reader reported its absolute path, and the published reader passed. The dependency check also reports missing command names and the reader's exit code when available. **173 focused tests and 264 subtests passed.** [Waypoints setup](workflows/physical-waypoints.md#local-calibration-and-dependency-checks)

**2026-11-23 — the Workbridge portable gate passed from a clean LEGION checkout at `63a39c8`.** The locked install and **1,513 tests** passed, with four skips. The rerun used a temporary directory inside the checkout and passed the Git audit case that failed at `2b5264c` when its invalid fixture inherited the parent repository. Isolated stdio verified both desktop tool registrations and all four research registrations. The six staged desktop files matched their manifest. The separate `test:rift:companions` command passed **46 tests** with only the RPT and RRE analyzers copied into a workspace with spaces. The full historical Workbridge release gate remains blocked by the AMD-DESKTOP inputs and host requirement. [Portable validation](../artifacts/workbridge-portable-legion-63a39c8.log) · [First run](../artifacts/workbridge-portable-legion-2b5264c.log) · [Stdio probe](../artifacts/workbridge-stdio-legion-63a39c8.json)

**2026-11-23 — Workbridge can check the staged WinApp dependency without querying windows.** On LEGION, the staged desktop helper at Workbridge commit `2b5264c` reported WinApp 0.7.1 with `WORKBRIDGE_WINAPP_EXE` set and the executable removed from the test shell's PATH. Removing the override produced `WINAPP_NOT_INSTALLED`. **66 desktop tests passed, with one skip.** The active Workbridge installation still lacks the desktop runtime manifest and capture runners. [Capture setup](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-23 — the physical setup examples use the configured Python.** On LEGION, WGC's 31 offline self-checks passed with the published probe, and the PATH Python blocked image verification because it lacked Pillow. The prepared Python selected by `RIFTREADER2_PYTHON` passed the entire WGC startup check. From a fresh checkout with Python removed from the test shell's PATH, the documented Waypoints, WGC, ReaderBridge, NPC survey, Telemetry, and development prerequisite commands passed. Workbridge reported the two missing capture runners. [Portable checklist](workflows/development.md#reuse-local-tools-from-a-fresh-checkout)

**2026-11-23 — the full validation gate passed from a fresh relocated LEGION checkout at `f8f32e8`.** The checkout contained spaces and started without local configuration, a local Python environment, or build outputs. With the Python configured for Waypoints, the gate passed **1,957 .NET tests, 5,091 Python tests, and 4,620 Python subtests**, with **100 Python skips**. The newly published reader advertised all three ReaderBridge commands in the dependency check from outside the checkout. Native smoke, real Lua 5.1 and C# contracts, formatting, deterministic replay, and repository links also passed. [Validation log](../artifacts/validation-legion-f8f32e8.log)

**2026-11-23 — offline RR2R1 replay can verify the immediately preceding capture.** On LEGION, the replay used copies in a separate folder with spaces and verified both retained 64 MiB scopes and their shared resume cursor. Both scopes contain zero copied candidates. A different predecessor was refused before output creation. **84 focused tests and 38 subtests passed.** [Relocated replay report](../artifacts/rr2r1-resume-relocated-legion-20261123-verified/summary.json)

**2026-11-23 — ReaderBridge can check its native dependencies before selecting RIFT.** On LEGION, `--check-dependencies` opened the previously published reader from outside the checkout and verified all three required commands. A wrong host and a missing explicit reader were refused. The check reports the publisher as unverified until a live acquisition. **193 focused tests and 201 subtests passed.** [ReaderBridge workflow](planning/implementation-roadmap.md#remaining-work-ranked)

**2026-11-23 — Workbridge release validation accepts a separate Telemetry archive.** On LEGION, Workbridge commit `ce38c64` lets the release builder and bounded runner point the historical tests at a retained archive while the ordinary tools use the active workspace. The staged preflight verified the build 1179 executable and the pinned RRE parser recovered from local Git history. The archived suite still requires AMD-DESKTOP, and the build 1177 executable, Telemetry reader source, and three saved reports remain missing from the LEGION archive. **111 portable research tests, six release and bounded-runner tests, and five archived wrong-host tests passed.** [Staged prerequisite report](../artifacts/workbridge-release-prerequisites-legion-separate-archive.json)

**2026-11-23 — full validation passed from a fresh relocated LEGION checkout at `38158a7`.** The checkout path contained spaces and started without local settings, a checkout Python environment, or build outputs. With only `RIFTREADER2_PYTHON` set, validation selected the prepared Python environment and discovered the pinned .NET 10.0.302 SDK. The gate passed **1,957 .NET tests, 5,088 Python tests and 4,612 Python subtests**, with **100 Python skips**. Native publishing and smoke checks, real Lua 5.1 and C# contracts, formatting, deterministic replay, and repository links passed. On the same code revision, the published reader passed the Waypoints, WGC, NPC survey, and Telemetry dependency checks. Offline NPC plan replay verified the retained addon bytes and reproduced ten native level candidates. The Workbridge capture check still reports two missing deployed runners. [Validation log](../artifacts/validation-legion-38158a7.log) · [Portable setup](workflows/development.md#reuse-local-tools-from-a-fresh-checkout)

**2026-11-23 — validation can reuse the Python configured for Waypoints.** On LEGION, the resolver found a prepared `RIFTREADER2_PYTHON` outside a relocated checkout and passed its package, Tcl/Tk and Lua 5.1 checks. Checkout-local environments retain priority, and a Python without validation packages can still fall through to a working candidate. `-LuaPython` and `RIFTREADER2_LUA_PYTHON` retain explicit override behavior. **10 focused tests and two subtests passed.** [Validation setup](workflows/development.md#restore-build-and-test)

**2026-11-23 — ReaderBridge v3 verifies its player through the local native reader.** The read-only acquisition now checks the same player before and after collecting the two advancing generations. It uses the configured published executable for both identity reads and the packet evidence, and resolves caller-relative paths before starting native commands. The movement calibration and game-window readiness check belonged to the old Waypoints adapter. On LEGION, the published reader advertised all three required commands. A wrong host and missing reader were refused before output creation. **75 focused tests and 29 subtests passed**, including refusal to publish after a simulated player change. [ReaderBridge workflow](planning/implementation-roadmap.md#remaining-work-ranked)

**2026-11-23 — Waypoints uses the registered Windows Local AppData folder for sessions.** On LEGION, the native lookup found the shared session path with a different `LOCALAPPDATA` in the caller environment. A relocated-profile fixture discovered both the new helper path and a live legacy session. An explicit transport root kept discovery scoped to that root. **121 focused tests and 182 subtests passed** across transport, CLI, launchers and GUI fixtures. [Waypoints workspace](workflows/physical-waypoints.md#waypoints-workspace)

**2026-11-23 — a second LEGION restart interrupted the relocated validation at `38158a7`.** All 1,957 .NET tests passed. The native publish stage stopped as Windows initiated a restart at 05:56 EST. The same publish command succeeded after reboot with zero warnings or errors. [Interrupted rerun log](../artifacts/validation-legion-38158a7-interrupted.log)

**2026-11-23 — Windows restarted during the relocated validation at `1e77bdb`.** On LEGION, all 1,957 .NET tests, the published native smoke, and the Lua/C# contracts passed. The Python log ended at 92% with no failure recorded and no final result. The Windows System event log recorded the restart at 05:50 EST. [Interrupted validation log](../artifacts/validation-legion-1e77bdb-interrupted.log)

**2026-11-23 — full validation passed from a fresh relocated LEGION checkout at `72055f7`.** The checkout path contained spaces and had no local settings or native build outputs at startup. With the configured SDK and Python, the gate passed **1,957 .NET tests, 5,081 Python tests and 4,612 Python subtests**, with **100 Python skips**. The corrected marker-playback fixture, published native smoke, Lua/C# contracts, deterministic demo, format and repository links all passed. [Validation log](../artifacts/validation-legion-72055f7.log) · [Portable setup](workflows/development.md#reuse-local-tools-from-a-fresh-checkout)

**2026-11-23 — a relocated LEGION checkout exposed a Waypoints fixture race.** At `6d58e8d`, locked builds, **1,957 .NET tests**, the published native smoke and the Lua/C# contracts passed. Python reported **5,078 passed, one failed, 100 skipped and 4,612 subtests passed**. The marker-playback fixture started with a mocked beacon reader but no pose. That let a beacon update clear the initial refresh before the fixture observed Record readiness. The fixture now activates its marker explicitly. **38 focused tests and seven subtests passed**, with one skip. Deterministic demo replay passed separately. On the same checkout, the configured Python environment passed prerequisites, and WGC, Waypoints, the NPC survey and Telemetry passed their dependency checks. The default PATH Python lacked the validation packages. [Validation log](../artifacts/validation-legion-6d58e8d.log) · [Portable setup](workflows/development.md#reuse-local-tools-from-a-fresh-checkout)

**2026-11-23 — prepared-map Waypoints can use a RiftWorld checkout and Python outside its own directory tree.** On LEGION, a detached RR2 checkout in a path with spaces and no sibling RiftWorld found both tools through the configured environment. Using the retained Watch map, native movement receipt and zone context, the offline planner reported full destination coverage and produced the same six waypoints and two stops as the saved stop-aware route. It sent no input and left the current route alone. **92 focused tests and 47 subtests passed.** [Setup](workflows/physical-waypoints.md#prepared-map-destinations) · [Watch plan](../artifacts/destination-portable-watch-legion-1bb17e7c1f/plan.json)

**2026-11-23 — the Telemetry target series can check local startup dependencies before selecting RIFT.** The dependency-only command recognized 64-bit Python and both required commands in the published reader on LEGION. It refused a foreign host and a missing explicit reader. A metadata inventory found all three installed Telemetry files. Independent replay from a copied folder reproduced two candidate continuity observations and zero observed A–B–A cycles. **179 focused tests and 94 subtests passed**, with three skips. Live changed-target confirmation remains pending. [Setup](workflows/development.md#current-live-workflow-on-physical-windows) · [Telemetry inventory](../artifacts/addon-inventory/20261123T092529Z-827193d7/pc.json)

**2026-11-23 — fresh-checkout validation passed on LEGION at `325170d`.** The full gate passed **1,957 .NET tests, 5,070 Python tests, and 4,608 Python subtests**, with **100 Python skips**. Waypoints found the newly published reader and the verified LEGION calibration. The NPC survey preflight verified all four required native commands and its installed addon files. A saved NPC plan replayed with verified addon bytes and 10 native level candidates. WGC passed **31 offline checks** with the published facing reader. The independent Workbridge check still reports missing `dist/desktop-ui.mjs` and `dist/desktop-capture.mjs`. [Full validation log](../artifacts/validation-legion-325170d.log) · [Capture setup](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-23 — the metadata-only addon inventory uses the local Windows Documents folder.** Running from outside the checkout on LEGION, it inventoried **51 AddOns entries** and found all seven RiftReader2 package files. Windows reported each package file as a pinned cloud reparse file. **63 focused tests and nine subtests passed**, including a regular-file inventory under a redirected Documents fixture. [Metadata workflow](workflows/addon-sync.md#inspect-addon-metadata) · [LEGION inventory](../artifacts/addon-inventory/20261123T090503Z-d16db4c5/pc.json)

**2026-11-23 — the NPC join compares native levels against both retained Lua frames.** On LEGION, offline fixtures confirmed that matching levels can be compared with the native candidate when both Lua readings fit the comparison window. A changed, unavailable or out-of-window Lua reading leaves level agreement unavailable. The report keeps both API level candidates. **71 focused tests and 42 subtests passed.** Live Lua level confirmation remains pending. [NPC level comparison](reference/physical-nearby-npc-correlation-2026-11-21.md)

**2026-11-23 — NPC bind plans carry the original process and capture deadline.** The generated capture command pins the process start ticks and executable SHA-256 and uses the plan's existing join deadline. On LEGION, an expired command returned `survey-bind-plan-expired` before creating an output directory. Simulated same-PID changes to the start time and build blocked before survey reads, and expiration during a scout blocked publication. **112 focused tests and 103 subtests passed.** [NPC survey preparation](reference/physical-nearby-npc-correlation-2026-11-21.md#prepare-and-replay-a-saved-bind-plan)

**2026-11-23 — NPC survey prerequisites passed on LEGION.** From outside the checkout, `--check-dependencies --include-levels` verified the installed Casting survey files and the published reader's four required commands. It reported the two checks independently when either configured path was missing. New bind plans include the resolved reader path in the generated capture command, including when `RR2_NATIVE_READER` supplied it. **109 focused tests and 101 subtests passed.** The next live level comparison still needs an advancing survey from the active RIFT process. [NPC survey preparation](reference/physical-nearby-npc-correlation-2026-11-21.md#prepare-and-replay-a-saved-bind-plan)

**2026-11-23 — local addon verification uses the Windows Documents folder.** On LEGION, both addon checks found their installed files from outside the checkout. The Casting NPC survey module and its manifest passed the installed-configuration check. The main RiftReader2 addon has four CRLF files where the checkout uses LF. All seven files agree after newline normalization. The verifier lists those four paths under `lineEndingOnly` and retains the exact-byte gate. **159 focused tests and 80 subtests passed.** [Addon verification workflow](workflows/addon-sync.md#check-the-local-windows-installation) · [Main addon report](../artifacts/addon-sync/20261123T083531Z-75549b51/pc-result.json)

**2026-11-23 — fresh-checkout validation passed on LEGION at `ce8f073`.** The full gate passed **1,957 .NET tests, 5,056 Python tests, and 4,602 Python subtests**, with **100 Python skips**. The published native smoke, Lua/C# contracts, formatting and deterministic replay passed. From outside the checkout, Waypoints doctor found the new published reader and the verified LEGION calibration stored in the main checkout. The Workbridge preflight reported both missing deployed capture runners before service discovery, even with the configured CLI absent. WGC and its native-facing dependency check passed independently with **31 offline WGC checks**. [Full validation log](../artifacts/validation-legion-ce8f073.log) · [Capture setup](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-23 — Workbridge capture can use a configured Node executable.** On LEGION, `RR2_WORKBRIDGE_NODE` selected WinGet Node **24.20.0** even with its install directory removed from PATH. The dependency check reports the executable and version before asking Workbridge for its capture tools. An unavailable explicit path blocks before RIFT selection. The default CLI still reports a `0.16.5-dev` and `0.16.4-dev` mismatch. The matching local CLI reached the service and identified the missing deployed `desktop-ui.mjs` and `desktop-capture.mjs` runners. WGC independently passed **31 offline checks**. **125 focused tests and 94 subtests passed.** [Capture setup](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-23 — Workbridge can check archived Telemetry prerequisites from any Windows host.** The isolated Workbridge branch at `c62458c` reports the expected host, Python, Capstone, and file hashes before the historical release tests. On LEGION, Python **3.14.10**, Capstone **5.0.7**, and all four pinned scripts passed. Under `C:\work`, both RIFT baseline executables, the Telemetry reader source, and three historical reports were missing. The active RRE analyzer had a different hash. The archived suite still requires AMD-DESKTOP. **34 focused tests and five archived host-refusal tests passed.**

**2026-11-23 — external-tool setup passed from a fresh LEGION checkout at `f6d5b52`.** The checkout started without local settings, Debug native binaries, or a local virtual environment. Waypoints reported the missing reader and calibration with defaults, then passed with the published reader and verified calibration supplied from outside the checkout. WGC passed **31 offline checks**, Qt **6.12.0** and DXcam **0.3.0** loaded, and the configured Rerun exported and verified a saved recording. With those local overrides present, the full gate passed **1,957 .NET tests, 5,053 Python tests, and 4,595 Python subtests**, with **100 Python skips**. The later caller-relative launcher change passed **95 focused tests**. Workbridge capture still reports the `0.16.5-dev` CLI and `0.16.4-dev` service mismatch. [Portable setup](workflows/development.md#reuse-local-tools-from-a-fresh-checkout) · [Validation log](../artifacts/validation-portable-legion-f6d5b52.log)

**2026-11-23 — Waypoints preserves caller-relative route and calibration paths.** Both Windows launchers preserve the shell's working directory when starting Waypoints. On LEGION, **95 focused tests and 179 subtests passed**, including the real batch files invoked from outside a fixture checkout with relative paths containing spaces. [Waypoints launch and setup](workflows/physical-waypoints.md#local-calibration-and-dependency-checks)

**2026-11-23 — Waypoints Qt markers accept a configured Python on LEGION.** `RR2_OVERLAY_PYTHON` selects a local Qt environment, with the checkout's overlay environment or native presenter still available by default. A missing explicit interpreter is refused before marker files or a child are created. LEGION loaded **Qt 6.12.0** and **Pillow 12.3.0**, and the overlay CLI started in help mode. **83 focused tests and 40 subtests passed.** [Waypoints visualization setup](workflows/physical-world-screen.md)

**2026-11-23 — optional Rerun export and viewing accept a configured Python on LEGION.** `RR2_RERUN_PYTHON` selects the local visualization environment. From outside the checkout, the configured Rerun **0.43.1** environment exported the copied saved-view sources and verified the **97,895-byte** recording. **96 focused tests and 43 subtests passed.** The viewer command was verified without opening a window. [Recording](../artifacts/rerun-configured-legion-233f4a4d34/view.rrd) · [Save view and Rerun setup](workflows/physical-world-screen.md)

**2026-11-23 — clean-checkout validation passed on LEGION at `7ef65f2`.** The full gate passed **1,957 .NET tests, 5,048 Python tests, and 4,593 Python subtests**, with **100 Python skips**. The published native smoke, Lua/C# contracts, formatter, deterministic demo and repository checks passed. The later local calibration discovery change at `b08f08b` passed its focused tests and the offline doctor with the new published reader. The published WGC probe passed all 31 checks. Workbridge capture still reports a `0.16.5-dev` CLI and `0.16.4-dev` service mismatch. [Clean validation log](../artifacts/validation-clean-legion-7ef65f2.log)

**2026-11-23 — LEGION’s measured Waypoints calibration was recovered and installed locally.** The retained RiftWorld bundle at `C:\work\RiftWorld\artifacts\p0-legion-watch-clear-ground-calibration-20261122` matched the successful route's basis SHA-256 `37B27832F7F0A112BEB6EB3D680F22D5415A7263E0A0108D2F9BF54827787E8E`. All **12 source reports** replayed. The verified copy is in `.local/waypoints-calibration/legion`, which Waypoints and doctor now discover by host. The default dependency-only doctor reported ready from outside the checkout without selecting RIFT. **111 focused tests and 185 subtests passed.** [Waypoints calibration setup](workflows/physical-waypoints.md)

**2026-11-23 — LEGION validation rerun isolated one loopback test failure.** The first run at `af62259` exposed empty Git configuration values disappearing from the Lab Codex subprocess environment. Commit `b108ba1` preserves those values and the rerun cleared that group. The rerun passed **1,957 .NET and 5,047 Python tests**, with one Winsock abort in the unauthorized-request fixture. The fixture now sends an empty body and checks both the unauthenticated refusal and the authenticated validation error. **89 focused tests and 30 consecutive repetitions of the corrected test passed.** Deterministic demo and repository links passed separately. [Full rerun log](../artifacts/validation-clean-legion-b108ba1.log)

**2026-11-23 — Save view can use a local DXcam Python and published telemetry reader.** `RR2_DXCAM_PYTHON` selects the interpreter for the explicitly requested desktop backend. The selected Save view reader reaches both native reads around that frame. LEGION's overlay environment has **DXcam 0.3.0** and the capture packages. The standalone probe refused a missing reader before selecting RIFT. **106 focused tests and 55 subtests passed**, including refusal before focus when the configured interpreter is missing. [Save view workflow](workflows/physical-world-screen.md)

**2026-11-23 — Waypoints can verify a portable calibration folder at startup.** `--basis` and `RR2_WAYPOINTS_BASIS` accept a complete saved folder. Waypoints and doctor replay the 12 source reports and use the basis tied to that replay. On LEGION, **167 focused tests and 221 subtests passed**, including a copied synthetic bundle and refusal after source tampering. A retained successful route identifies its LEGION basis by SHA-256, but the original basis file was absent from the checkout and the local artifact locations inspected. [Calibration workflow](workflows/physical-waypoints.md)

**2026-11-23 — Waypoints and physical reads can share a published native executable.** `RR2_NATIVE_READER` selects the local build for Waypoints preflight, pose and marker reads, movement, and key-release recovery. An explicit reader option takes precedence in commands that accept it. From outside the checkout on LEGION, the published reader advertised all 15 native reads, and the Waypoints doctor found it and reported the missing default calibration. **351 focused tests and 338 subtests passed**, including mocked movement and key-release recovery using the configured executable. [Native reader setup](workflows/development.md#publish-the-local-native-reader)

**2026-11-23 — staged Workbridge Telemetry tests accept the local Capstone interpreter.** Commit `3ef7960` in the isolated Workbridge checkout uses `WORKBRIDGE_RIFT_PYTHON` for the archived Telemetry test drivers. On LEGION, the configured Python had Capstone **5.0.7**. **33 focused tests and five archived host-refusal tests passed.** The full archive suite still requires AMD-DESKTOP and exact retained files. LEGION's `C:\work` lacks both baseline executables, the Telemetry reader source and three historical reports. Its active RRE analyzer has a different hash from the archive pin. The previously verified historical copy remains available in the isolated diagnostics folder.

**2026-11-23 — the retained keyed level and selected-target profile replayed on LEGION.** Build 1179, PID **33140**, unit `u800000009A055920` returned level **14** in both native readers. Replay verified the original profile sources and keyed source hash, matched the process, player, selected unit and entity, and checked the 30-second window. The CLI refused a wrong keyed hash. **58 focused tests and 38 subtests passed, with one skip.** Independent UI or Lua level confirmation remains pending. [Profile](../artifacts/physical-portable-checks-legion-554c86f029/target-profile/profile.json) · [Keyed level source](../artifacts/physical-portable-checks-legion-554c86f029/selected-keyed-level.json)

**2026-11-23 — Waypoints can check local dependencies before RIFT starts.** `doctor --local --dependencies-only` checks Tcl, native facing command startup and whether the calibration file belongs to the current host. On LEGION, Tcl and the reader passed. The default `config/physical-movement-basis.legion.json` was absent. `RR2_WAYPOINTS_BASIS` can point Waypoints and doctor at a measured local file outside the checkout. Calibration preflight accepts a published reader for the initial inspection, settled facing sample and final inspection. **179 focused tests and 270 subtests passed.** [Waypoints setup](workflows/physical-waypoints.md)

**2026-11-23 — clean-checkout validation passed on LEGION at `fdeb65b`.** The gate passed **1,957 .NET tests**, **5,040 Python tests**, and **4,586 Python subtests**, with **100 Python skips**. The published native smoke test, Lua/C# contracts, formatter, deterministic demo and repository links passed. The new native publish advertised all 15 read commands. The later manual-motion and WGC changes passed their focused checks. LEGION's Workbridge capture preflight still reports a version mismatch between the `0.16.5-dev` CLI and `0.16.4-dev` service. [Full validation log](../artifacts/validation-clean-legion-fdeb65b.log)

**2026-11-23 — WGC capture accepts a standalone publish on LEGION.** Set `RR2_WGC_PROBE` to the local executable. From outside the checkout, a fresh Release publish and the selected native facing reader passed dependency checks. WGC passed all 31 offline checks. A copy containing only the executable failed at startup. **115 focused tests and 83 subtests passed.** The manual motion probe also accepts a published reader for its capability check and both samples, with **62 focused tests and 95 subtests passed**. [Capture dependencies](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-23 — physical Telemetry zone and target series accept a published reader.** The same local executable supplies the zone survey, both zone and target endpoints, and any stale-scope retry. On LEGION, both entry points refused a missing reader before creating output. **187 focused tests and 91 subtests passed, with seven skips.** [Physical Windows workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-23 — RR2A1 and RR2R1 capture accept a published reader.** RR2A1 uses one executable for both Lua scans and every native position bracket. RR2R1 accepts a published decoder DLL and local .NET host for nonce-bound capture assessment or offline replay. On LEGION, the three capture entry points refused a missing reader before creating output. **113 focused tests and 72 subtests passed, with one skip.** Live Lua agreement remains unverified. [Physical Windows workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-23 — The imported Watch destination ran on LEGION.** The destination planner adopted a Detour route for Atank from a local RiftWorld patch and preserved both stops from the native stationary-pair receipts. RR2's headless runner credited the nearby projected entry guide within its usual position and height limits, then completed the route with zero manual replans. The first launch exposed an automatic pause at that guide and refused its apparent vertical grade before input. A fresh arrival read matched the released run and confirmed an XZ error of 0.260 units against the destination's 0.30-unit tolerance. **79 focused .NET tests and 135 Python tests passed.** [Physical Waypoints workflow](workflows/physical-waypoints.md)

**2026-11-23 — the NPC survey workflow accepts a published reader.** `--native-reader` selects the nearby reader and the player-context reader in the generated auto-map command. Seeded surveys also use that reader for scout and fragment reads. The capture and join commands resolve their scripts by absolute path. On LEGION, `--check-addon` verified the installed Casting manifest and NPC survey Lua bytes from outside the checkout. The running addon's activation remains unverified. **102 focused tests and 17 subtests passed.** [NPC survey preparation](reference/physical-nearby-npc-correlation-2026-11-21.md#prepare-and-replay-a-saved-bind-plan)

**2026-11-23 — clean-checkout validation passed on LEGION at `f8aaabd`.** The full gate passed **1,953 .NET tests**, **5,035 Python tests**, and **4,586 Python subtests**, with **100 Python skips**. It also passed the published native smoke test, formatter, deterministic demo, and repository checks. The clean checkout's published reader advertised all 15 native reads. LEGION's pinned Rerun installation exported and verified a synthetic recording. The subsequent collector change at `8412caf` passed its focused tests separately. [Full validation log](../artifacts/validation-clean-legion-f8aaabd.log)

**2026-11-22 — Atank completed the fixed Watch pillar route automatically on LEGION.** The ordinary continuous mover now uses RR2's exact-build position and facing readers on RIFT 1179. It can use its bounded return after a released short leg crosses the goal and settles within 0.50 units. The first outbound attempt halted after an overshoot. With the fix, RR2 settled at both turns and arrived in both directions with keys released, zero manual replans and final XZ errors of 0.127 and 0.220 units. **77 focused .NET tests and 123 Python tests passed.** The prepared-map destination importer still requires a qualified scene transform. [Physical Waypoints workflow](workflows/physical-waypoints.md)

**2026-11-22 — physical collectors accept a published reader.** The nearby-unit, selected-target profile, and player-state CLIs now accept `--native-reader`. Each uses the selected path for all component reads. On LEGION, a missing reader was refused by all three CLI entry points before output creation. **66 focused tests and 11 subtests passed, with one skip.** The keyed-level physical acceptance is pending. [Physical Windows workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-22 — Waypoints can select a published reader for Save view.** The launcher and `rr2-waypoints.cmd app open` accept `--view-native-reader` for a new window. Save view forwards the selected path to the WGC facing bracket, zone context, nearby positions, and unit names. A missing reader fails before process selection or output creation. On LEGION, **163 focused tests and 199 subtests passed** using synthetic capture and GUI fixtures. [Save view workflow](workflows/physical-world-screen.md)

**2026-11-22 — WGC native-facing checks accept a published reader on LEGION.** `observe_target.py --check-dependencies --native-facing` checks WGC and the selected facing reader without selecting a game process. A current and a previous published reader both passed. A missing path blocked the check. The same optional `--native-reader` path reaches both sides of the synthetic frame bracket. **119 focused tests and 138 subtests passed.** [Observation workflow](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — the physical reader can select a published build and check it offline.** `physical_rift.py --native-reader` selects a local executable for read-only commands. `--check-native-reader` starts its help command without selecting a game process. On LEGION, the new isolated publish advertised all **15** read commands, including keyed unit levels. The previous publish's help omitted the keyed-level command. The published native smoke and **88 focused tests with 214 subtests** passed. The first physical keyed-level acceptance is still pending. [Native telemetry workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-22 — synthetic typed-inline archive trial is portable on LEGION.** The PowerShell trial resolves the verifier relative to its script and accepts Python from `-Python`, `RIFTREADER2_LUA_PYTHON`, or `PATH`. Both `PATH` discovery and an explicit override passed from outside the checkout. Each run recovered eight files from two SHA-verified captures of the trial process's own test buffer. An invalid explicit interpreter failed before creating output. **27 focused tests and 39 subtests passed.** Evidence: `artifacts/portable-inline-archive-legion-20261122` and `artifacts/portable-inline-explicit-python-legion-20261122`. [Trial contract](reference/self-contained-api-reference.md)

**2026-11-22 — Workbridge release tests verify the staged telemetry tools.** Workbridge commit `1309fde` locates archived fixtures under the selected `-WorkspaceRoot` and runs telemetry scripts from the staged checkout. A fresh Windows Git archive preserved all four retained tool hashes, and **104 focused tests passed**, including five host refusals. The exact historical RRE analyzer was recovered from local Git commit `a3d7583` and verified in `C:\work\workbridge-diagnostics\rr2-legion-archived-rre-a3d7583\verified`. The historical suite still requires AMD-DESKTOP and the remaining archived inputs. The running service stayed in place.

**2026-11-22 — Workbridge offline research accepts the local Python installation.** Workbridge commit `eae8f6d` on `codex/portable-rift-python` adds `WORKBRIDGE_RIFT_PYTHON` for offline sessions, patch comparisons, and the research coordinator. An explicit CLI `--python` takes precedence. On LEGION, **97 focused tests passed**, the 25-file research runtime verified, and both CLI paths produced verified synthetic bundles. The isolated Workbridge checkout is `C:\work\workbridge-diagnostics\rr2-legion-portable-rift-python`. The running service is still **0.16.4-dev**. Full release validation still requires the retained baseline executables, Telemetry source, and archived reports.

**2026-11-22 — WGC dependency check verifies probe startup on LEGION.** The preflight runs the existing offline self-test. The installed build passed all **31 checks**. An isolated copy containing only the executable had previously reported ready and now exits blocked with the probe's startup code. Both checks ran without selecting a RIFT window or capturing a frame. **94 focused tests and 64 subtests passed.** [Capture dependency check](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — clean-checkout release validation passed on LEGION at `c25e42a`.** The pinned **10.0.302** SDK and prepared Python passed the full `scripts/validate.ps1` gate, including **1,953 .NET tests**, **5,027 Python tests**, **4,579 Python subtests**, and **100 Python skips**. The published native smoke, deterministic demo, formatter, and repository checks passed. The direct composite CLI follow-up at `c81b1e4` passed its focused replay suite. [Full validation log](../artifacts/validation-clean-legion-c25e42a.log)

**2026-11-22 — optical-edge and composite evidence can replay from copied archives.** The optical analyzer accepts `--archive-dir` and `--riftworld-root`. The direct composite command accepts `--retained-frame` with copied image and receipt paths. Both verify source hashes and preserve the original capture host. On LEGION, **43 focused tests and 19 subtests passed, with 32 skips**. A synthetic frame replayed after its original path disappeared and rejected a modified PNG. The original screenshots and courtyard mesh were absent on LEGION. [Replay commands](workflows/physical-world-screen.md#offline-screenshot-pixel-to-3d-mesh-candidate-surfaces-p1-november-16)

**2026-11-22 — Workbridge release staged for dependency diagnosis on LEGION.** The isolated **0.16.5-dev** build from `9358830` produced all six desktop helpers, each verified against the payload manifest. The local stdio probe passed with **71 tools**. The official suite returned **1,418 passed, 172 failed, 4 skipped**. A process-scoped `RemoteSigned` retry passed **119** PowerShell-dependent tests. The offline research tests expected two companion Python analyzers and a hard-coded `C:\Python314\python.exe`. Copying the analyzers and configuring the installed Python in a disposable prototype passed **44** focused tests. Full release validation still needs retained RIFT baseline executables, Telemetry source, and archived reports absent from LEGION. The run issued no validation receipt. The active **0.16.4-dev** service still lacks the two capture helpers, and the WGC dependency check passed. The local attempt is `C:\work\workbridge-diagnostics\rr2-legion-wb-9358830-20261122a`. [Capture setup and checks](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — Workbridge capture dependency isolated on LEGION.** An explicit `RR2_WORKBRIDGE_CLI_ROOT` can select a matching local CLI while the service state and desktop evidence stay under `RR2_WORKBRIDGE_ROOT`. The staged `legion-desktop-runtime-20261108-01/payload` CLI authenticated to the running **0.16.4-dev** service and found both window capture tools. A read-only `desktop_windows` lookup returned `DESKTOP_TREE_UNSETTLED`. The running deployment lacks `dist/desktop-ui.mjs` and `dist/desktop-capture.mjs`, and preflight now identifies both files. The WGC-only check still exited **0**. No capture was attempted. **125 focused tests passed.** [Capture setup and checks](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — full repository validation passed on LEGION.** A detached checkout at `0db45bc` completed `scripts/validate.ps1` with SDK **10.0.302** and the prepared Python environment found on `PATH`. The formatter passed after Roslyn verified identical syntax, token text and non-whitespace trivia in all **106** reformatted C# files. The locked restore, Release build, published native smoke test, Lua/C# contracts, scheduler mocks, **1,953 .NET tests**, and **5,022 Python tests** passed. Python skipped **100** tests. Deterministic demo reports had identical SHA-256 `EE21B8985DBFEBB22444E483CE63C42468FFBACB7853DB1BC9D8F2D174B762E5`. Repository link and text checks passed, and both recorded route files kept their original hashes. The run is retained at `artifacts/validation/20261123T033012Z-7dd1856d` with log `artifacts/validation-clean-legion-0db45bc.log`. [Validation workflow](workflows/development.md#restore-build-and-test)

**2026-11-22 — WGC dependencies ready on LEGION.** The pinned **10.0.302** SDK restored and built the probe with zero warnings or errors, and all **31 offline checks** passed. The shared Workbridge desktop-evidence directory is present and clear. The WGC-only check exited **0** using the prepared Python environment, and read-only inspection pinned the visible build-1179 window at PID **43544**, HWND **15011006**. The probe attempted no capture and sent no input. The Workbridge window backend still reports a **0.16.5-dev CLI / 0.16.4-dev service** mismatch. [Capture setup and checks](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — full Python rerun on LEGION cleared the Waypoints failures.** At `bf4d19d` the suite finished with **5,017 passed, 100 skipped, and one failed**. The remaining loopback identity test hit WinError 10053 when waiting for the response to an unauthenticated POST with a body. The test now checks the bearer and origin refusals with empty requests and separately checks invalid and valid authenticated payloads. The corrected test passed **20 consecutive runs**, and **41 focused identity/controller tests passed**. The full suite has yet to be rerun after this test adjustment. [Validation workflow](workflows/development.md#restore-build-and-test)

**2026-11-22 — landmark registration evidence replays from a copied folder on LEGION.** `physical_pixel_landmarks.py --retained-frame-dir` opens the copied image, WGC receipt and native reports and verifies the original SHA-256 pins. It checks the recorded capture hostname without requiring the replay machine to share it. A direct CLI run from outside the checkout reproduced the synthetic landmark results after the original files were removed. Changed source bytes and a repinned receipt naming a different machine were refused. **55 focused tests passed, 10 skipped** because the historical evidence was absent. [Offline pixel and mesh workflow](workflows/physical-world-screen.md#offline-screenshot-pixel-to-3d-mesh-candidate-surfaces-p1-november-16)

**2026-11-22 — Waypoints GUI regression groups pass on LEGION.** The withdrawn-window tests now use a complete simulated RIFT identity and temporary helper directories for recording and receipts. Route editing tests select the route table explicitly, and STOP receipt tests pause periodic pose refresh before counting the verification samples. Playback tests verify the marker reader stops before an explicit retry can move, and that STOP stays latched if a marker shutdown signal fails. All eleven GUI suites that failed in the earlier broad run passed together with **108 tests and 9 subtests**. [Waypoints marker workflow](workflows/physical-waypoints.md#scene--beacons)

**2026-11-22 — Waypoints CLI tests verified with a simulated hostname on LEGION.** The broad Python run recorded **4,952 passed, 100 skipped, 63 failed and 20 teardown errors** before the fixes. The link checks now preserve empty Windows Git configuration values, and the Waypoints command tests now use an independent simulated host. Restart tests exercise an existing temporary calibration file and check the specific host, build, player and freshness refusals. **40 focused Waypoints tests and 13 validation/link tests passed after the fixes.** Waypoints GUI callback and state failures from the broad run still need triage. [Validation workflow](workflows/development.md#restore-build-and-test)

**2026-11-22 — validation discovers a prepared Python interpreter on LEGION.** In a temporary checkout path with spaces and no local environment, `validate.ps1 -CheckPrerequisites` passed over the first Python on `PATH` and selected a later interpreter with the required packages, Tcl and pinned Lua 5.1. An explicit override to the first Python reported its missing packages. The .NET resolver selected **10.0.302**. The C# formatter still reports whitespace violations in LF-normalized source files. [Validation setup](workflows/development.md#restore-build-and-test)

**2026-11-22 — backend-specific capture dependency checks verified on LEGION.** The WGC probe executable was found. The Python on `PATH` could not import Pillow, while the existing repository test environment loaded the image verifier. With that environment, the WGC check reported only the absent shared desktop-evidence directory. Workbridge reported the same missing directory and still returned a **0.16.5-dev CLI / 0.16.4-dev service** mismatch. Workbridge discovery now requires both the window lookup and capture tools. **118 focused tests passed.** No window was selected or captured. [Capture dependency checks](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — portable NPC bind plans replay on LEGION.** The preparation CLI retains the installed addon manifest and Lua file with their hashes alongside the native sources. Offline replay reproduced the same result from a copy of the build-1179 plan for PID **43544**, verified the addon bytes and recovered **10 selected IDs with 10 native level candidates**. An older plan replayed with addon evidence marked `recorded-only`. The new plan is `artifacts/npc-plan-portable-legion-fc03acfeaa/plan.json`, SHA-256 `562F681D5E87F324A8041BCF3CD37BFC84E1901B65C75020441C16517C3B8FC0`. **67 focused tests passed.** The plan awaits a live bind and independent Lua readings. [NPC plan workflow](reference/physical-nearby-npc-correlation-2026-11-21.md#prepare-and-replay-a-saved-bind-plan)

**2026-11-22 — portable Waypoints calibration folders replay on LEGION.** `physical_move_basis.py --bundle DIR` builds `movement-basis.json` from a preflight and the ten expected key/facing files. `--verify-bundle DIR` recomputes the result from the copied folder and verifies raw source hashes and saved rates. A complete synthetic folder replayed after copying. Edited source receipts and saved turn rates were refused. The genuine LEGION preflight folder reports all ten measurement files missing and produces no basis. **54 focused tests passed.** [Calibration folders](workflows/physical-waypoints.md)

**2026-11-22 — Waypoints calibration baseline prepared on LEGION.** The read-only preflight pinned build 1179, PID **43544**, start ticks **639309941054346253** and HWND **15011006**. It checked the native window and held inputs before and after capturing a settled facing burst at **94.7563°**. The preflight revalidated offline after both saved files were copied. The movement-basis builder can now match later measurements to this process, build, host and player, and checks that measurements follow the baseline. **108 focused tests passed.** Local report is `artifacts/calibration-preflight-legion-72f2715fef/calibration-preflight.json`, SHA-256 `F000822EF1D8BB6A66CF644B520E29BF0F0666956D0696AC0B1438965FEF0439`. Measured key trials remain pending. [Calibration workflow](workflows/physical-waypoints.md)

**2026-11-22 — Waypoints movement-basis builder accepts saved A/D measurements.** In addition to W/S/Q/E vectors, the offline builder can derive signed turn candidates from settled facing bursts and SHA-pinned bounded `move-key` receipts. Tests reproduced signed wraparound rates through the Waypoints consumer and rejected incomplete measurements, foreign hosts, position drift, reversed or overlapping brackets and incorrect angle signs. **66 focused tests passed.** On **LEGION**, a stationary three-sample burst on build 1179, PID **43544**, passed the facing-burst check at **94.7563°**. The local report is `artifacts/legion-calibration-facing-8d98221801.json` with SHA-256 `7AB33A59CD40A453D364DDEFC472DA4C087F65092780FDE70A513F00CB8F8645`. The local movement basis still awaits measured key trials. [Basis preparation](workflows/physical-waypoints.md)

**2026-11-22 — Waypoints local readiness verified on LEGION.** `rr2-waypoints.cmd doctor --local` reports prerequisites before a helper session exists. On LEGION it found Tcl **9.0.4**, the native reader executable and the current build-1179 RIFT window on PID **43544**. It identified the missing LEGION movement calibration. A second check with the bundled AMD-DESKTOP basis found the file and refused its host/build binding. Both checks exited **2** without opening a window or sending game input. **101 focused tests passed**, including unchanged session-based `doctor` dispatch. [Waypoints readiness checks](workflows/physical-waypoints.md)

**2026-11-22 — repository link validation verified on a clean checkout on LEGION.** The validation script now counts missing Git-ignored evidence links under `artifacts/` separately. A detached checkout contained only the tracked artifact guide and passed with **1,339 present links** and **157 links to absent local evidence**. Missing tracked files and unignored artifact links still fail. The combined link, SDK, capture and visualization checks passed **80 tests**. A separate read-only format audit reported **30,544 whitespace diagnostics across 106 C# files**. The formatter gate remains in place. [Validation setup](workflows/development.md#restore-build-and-test)

**2026-11-22 — validation discovers the pinned .NET SDK on LEGION.** `validate.ps1 -CheckPrerequisites` selected SDK **10.0.302** while **10.0.403** was first on `PATH`. Discovery checks the local installations and the pinned sibling of a version-named SDK installation. An explicit override to 10.0.403 still failed. The selected SDK ran **1,953 .NET tests** from the existing Release builds, and **12 focused Python tests** passed for SDK discovery and the standalone RIFT Update Analyzer. The full validation script's existing C# formatting failures remain open. [Validation setup](workflows/development.md#restore-build-and-test)

**2026-11-22 — Waypoints launchers verified on LEGION.** `Waypoints.cmd` and `rr2-waypoints.cmd` share one interpreter selection order. They use an explicit `RIFTREADER2_PYTHON`, a checkout-local `.venv`, Python on `PATH`, or Windows `py`. Both returned help on LEGION with only `py` on `PATH`. The console `Waypoints.cmd --check` returned exit 2 for the missing LEGION movement calibration after selecting build 1179, PID **43544**, and sent no game input. Normal window launches keep the chosen interpreter, including CLI `app open`. **87 focused tests passed**, including a checkout path with spaces, virtual environment selection, Windows Store alias handling, option forwarding and a bad override. [Waypoints quick start](../README.md#-quick-start)

**2026-11-22 — player-state replay across a RIFT restart on LEGION.** A new six-source capture on build 1179, PID **43544**, start ticks **639309941054346253**, replayed against the earlier bundle from PID **33140**, which had exited. The same-host comparator reported matching XYZ, HP **18,208**, zone ID candidate `z487C9102D2EA79BE` and **40 of 40** ordinary/unbuffed stat values. It checks both player-key candidates and the selector layout before comparing stats. Replay reproduced the full result from copies of both bundles. Same-epoch replay refused the two processes. **81 focused tests passed, 37 skipped** because required historical bundles were absent. Player continuity and independent Lua agreement remain unverified. Local report is `artifacts/physical-state-legion-postrestart-962f619f40/cross-epoch.json` with SHA-256 `4FE269C0A65DF2C19F79BB74AB7AB495C86260551389D170F36ED4EBDA797DBC`. [Capture and replay workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-22 — one read-only capture dependency check on LEGION.** `observe_target.py --target physical --expected-host LEGION --check-dependencies` found the WGC executable and reported the missing shared desktop-evidence directory and the Workbridge **0.16.5-dev CLI / 0.16.4-dev service** mismatch independently. The two local **0.16.4-dev** release payloads in the active installation lacked validation receipts and installed CLI dependencies. The dependency check used tool discovery, with no RIFT window selection or capture. The Workbridge window adapter now connects to the configured deployment's service state even when its file workspace is in a different directory. [Dependency check](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — configurable Workbridge deployment verified on LEGION.** `RR2_WORKBRIDGE_ROOT` sets the active local deployment for the Workbridge capture CLI and the desktop-turn checks in WGC, DXcam and Waypoints. The running LEGION Workbridge uses `C:\work\workbridge-mcp`; its canonical `.tools\desktop-evidence` directory is absent. A separate operator checkout has an empty directory and was excluded. A read-only tool listing reached the active service and returned `RUNTIME_MISMATCH` because the CLI expects **0.16.5-dev** and the server reports **0.16.4-dev**. The rebuilt WGC probe identified build 1179 at the new local PID **43544**, start ticks **639309941054346253** and HWND **15011006**, with a 2560 × 1369 client. WGC exercised identity inspection only. **153 Python tests and 31 native self-checks passed.** [Workbridge setup and checks](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — offline Waypoints gallery regenerated on LEGION.** The preview uses the local hostname, a temporary command directory and the current Activity widget. Its manifest records the example route's original capture host separately. LEGION generated **36** previews covering six tabs, two sizes and three fixture states. Every SVG and widget inventory parsed successfully. The Tk window stayed withdrawn and reported zero callback errors. **62 focused tests passed**, including the hostname regression with simulated RIFT-STATION. Local gallery is `artifacts/waypoints-preview-legion-bf2859aa4f/index.html`. [Preview workflow](workflows/physical-waypoints.md)

**2026-11-22 — portable player-state replay verified on LEGION.** Collection and replay now check each native source's recorded Windows executable path against the pinned process. Pair and history reports include the originating host, process identity and capture times. A fresh six-source capture on build 1179, PID **33140**, start ticks **639309502636680051**, replayed from a temporary copy. The earlier and newer receipts matched the zone ID candidate, XYZ, HP **18,208/18,208** and all **40** ordinary/unbuffed stat candidates. Replay rejected a source whose executable path was changed and whose hash was recomputed. **104 focused tests passed, 37 skipped.** The local pair report is `artifacts/physical-state-pair-legion-f0db65d2f4/pair.json` with SHA-256 `F1C9CBE05C6E227BD4D35945ADDE62F754ABD419910796687BA77199E69862EB`. [Capture and replay workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-22 — portable standalone Waypoints, Survival and Hunt admission.** Continuous preview and Survival/Hunt preflight accept any verified local Windows hostname and an exact RIFT PID. They use that host's movement calibration or `--basis`. Hunt preflight checks outbound route provenance against the current host, build and player. On **LEGION**, build 1179, PID **33140**, all three commands reached the local calibration check and refused a different hostname. The continuous preview also refused the bundled AMD-DESKTOP calibration. No focus change or game input occurred. The offline Hunt audit on LEGION accepted synthetic RIFT-STATION checkpoint and route progress evidence and refused a mismatched host in the return progress file. **196 focused tests passed.** Local evidence is `artifacts/portable-preflight-legion-98fe4271aa/summary.json` and `artifacts/hunt-audit-portable-legion-91cf72c043/summary.json`. [Hunt preflight and audit](reference/hunt-mission.md#commands)

**2026-11-22 — portable manual motion observation and replay on LEGION.** The read-only observer accepts any verified local Windows hostname and an exact RIFT PID. It saves two native position reports with hashes for independent offline replay. On **LEGION**, build 1179, PID **33140**, the two samples 2.797 seconds apart agreed at **(7215.8066, 872.56506, 3027.8308)**, with zero candidate planar displacement. Replay succeeded after the directory moved, and an explicit wrong-host request was refused. There was no game input or focus change. **138 focused tests passed, 26 skipped.** Evidence is `artifacts/manual-motion-legion-4927526275-replayed/manual-motion.json`, SHA-256 `91915C6D2BAAE7348404F3941B8707C5127A47E5F639F7DFE1BE1EF7071B6F18`. [Physical Windows workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-22 — newly saved Waypoints views replay after a directory move.** The view manifest and retained WGC, DXcam and optional unit sample inputs use paths relative to the bundle. WGC replay verifies the untouched original receipt plus the image and native file hashes. Existing absolute-path manifests still load in place. On **LEGION**, installed the pinned Rerun 0.43.1 environment. Two synthetic bundles labeled AMD-DESKTOP were moved into new directories, their original fixture files were removed, and both were reprojected and exported on LEGION. The original WGC `.rrd` and both regenerated recordings passed `rerun rrd verify`. No live capture, input or viewer launch was involved. Evidence is `artifacts/moved-view-replay-legion-c3bed5764d/summary.json`, SHA-256 `42EA224DEEE7E9B46408C0844B487697222B82C7EDDED2159D00EA1EE56EDBA8`. [View workflow](workflows/physical-world-screen.md)

**2026-11-22 — portable capture diagnostics and offline visual replay.** DXcam, its native bracket and the optional HWND pilot accept any verified local Windows hostname. The diagnostics check the shared Workbridge desktop turn at capture boundaries. Waypoints checks admission before requesting focus. Offline route and unit projections and Rerun export use the host in the retained evidence. On **LEGION**, both optional capture environments installed with clean dependency checks. The read-only window probe verified build 1179, PID **33140**, HWND **2361760**, and a 2560 × 1369 client. All three diagnostics withheld capture because the shared Workbridge desktop-evidence directory was absent. No pixels were captured, no focus changed and no game input was sent. Evidence is `artifacts/capture-admission-legion-ae377c5416/summary.json`, SHA-256 `9FC5B6A3D48378FA8BC6C3C86341150BEEC4F4B192C92361AD221689B36B24B5`. **249 focused tests passed, 9 skipped.** [Capture setup](reference/third-party-workflow-tools-2026-11-12.md#local-setup-and-use)

**2026-11-22 — host validation prerequisites verified on LEGION.** `requirements-validation.txt` installs the host test dependencies together. `validate.ps1 -CheckPrerequisites` verifies Python, Tcl, Lua 5.1 and the SDK pinned in `global.json`. LEGION was missing PySide6 and pytest, and the old setup instructions omitted NumPy. The default repository environment and a fresh environment both passed after installation. The check rejected the .NET 10.0.403 installation on `PATH` and accepted the separately installed 10.0.302 SDK. Validation now builds the standalone RIFT Update Analyzer with the selected SDK and runs both unittest cases and pytest functions. [Validation setup](workflows/development.md#restore-build-and-test)

All **1,953 .NET tests** and **118 focused Python tests** passed across targeted runs, including the analyzer, local PowerShell cache and Waypoints recording checks. The published native reader, Lua/C# contracts, scheduler mocks and deterministic demo also passed independently. Existing C# formatting violations still block the full validation script. The broader Python run was interrupted after reporting failures and has no passing result. The missing analyzer build and the stale recording test fixture were repaired and retested separately.

**2026-11-22 — Waypoints selects movement calibration by local hostname.** The Waypoints launcher and CLI use `config/physical-movement-basis.<lowercase-host>.json` or an explicit `--basis`, with the existing host, build and player checks. The offline calibration builder and reader accept evidence from additional Windows hostnames and reject mixed-host samples. All **182** focused tests passed. On **LEGION** with build 1179, PID **33140**, `--check` identified `config/physical-movement-basis.legion.json` as missing and sent no input. Live motion still requires measured LEGION calibration and an authorized session. [Waypoints launch and calibration](workflows/physical-waypoints.md)

**2026-11-22 — portable physical reservation and control-config preparation.** The preflight and config generator accept any verified local Windows hostname. On **LEGION**, preflight pinned build 1179, PID **33140**, start ticks **639309502636680051**, acquired and released the reservation, and refused a different hostname. The config generator created a matching host/agent pair in temporary storage using an eligible local IPv4 interface. No services started or input was sent. All **70** focused tests passed, including a simulated third Windows hostname. Waypoints `--check` blocked on the bundled AMD-DESKTOP movement seed. LEGION still needs its own matching movement basis. [Local preflight and config workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-22 — portable physical window observation route.** `observe_target.py --target physical` derives the target from the verified Windows hostname. Existing `physical-HOST` aliases still pin that named host. The WGC probe and focus-neutral route views use the same local host and fresh process/window checks. A read-only WGC inspection on **LEGION** pinned build 1179, PID **33140**, HWND **2361760** and reported a visible 2560 × 1369 client. The probe refused a different hostname. Evidence is `artifacts/wgc-inspect-legion-1e0126291d.json` with SHA-256 `10BDA4AE18BE746F281954555A4489CCC45AD63F2D8C2C23D9A4C4EDD40EC988`. The inspection exercised identity only. Live WGC pixel capture on LEGION requires the shared Workbridge desktop-evidence directory, which is absent in this deployment. [Observation workflow](workflows/target-observation.md#active-workflow-on-the-local-windows-host)

**2026-11-22 — portable RR2A1 and RR2R1 capture and replay on LEGION.** The XYZ bracket, RR2A1 collector and offline stats join use the recorded host. RR2R1 scan resume checks the original host and epoch, and saved scan replay works from another analysis machine. Two 512 MiB RR2A1 windows on build 1179, PID **33140**, retained eight advancing frames apiece with Lua and native coordinates agreeing within **0.005 units per axis**. The original bundle replayed from `artifacts/rr2a1-legion-wide-863d91c98a/summary.json`, SHA-256 `73EDDC70A0AA0965AE7983F83D91B56443083EA43A1CBA017CE60F716ACB072F`.

A later pair matched the original player's coordinates within **0.005 units** and linked **40 ordinary/unbuffed stat values** by owner and position. Both producer counters advanced between the two bundles, and both recorded zero planar displacement. The stats linkage is candidate-only. Evidence is under `artifacts/rr2a1-stats-legion-0175aa0b77/`. The RR2R1 probe and same-epoch resume scanned two 64 MiB scopes, with one rejected prefix and zero copied frames. A nonce-bound RR2R1 result remains pending. [Portable workflow](workflows/development.md#current-live-workflow-on-physical-windows)

**2026-11-22 — nearby levels available in one read-only capture on LEGION.** `--include-levels` saves and replays positions, names and numeric levels together. It checks player, process, build, unit key, entity address and capture time. An NPC bind plan on build 1179, PID **33140**, had native level candidates for **10 of 10** planned units. The three original sources replayed successfully. The retained nearby report is `artifacts/nearby-npc-levels-legion-d4c34001dc/native/nearby-report.json` with SHA-256 `ADF48D2136472DAD325D90ECBD5AF5978768A529F0BF253DFDF0244BBE866A40`. The plan was prepared without activation. Live Lua agreement remains pending. [Nearby reader and replay](reference/physical-native-nearby-units-2026-11-21.md#numeric-level-candidates)

**2026-11-22 — portable physical readers verified on LEGION.** Added local-host pinning for native, Telemetry and NPC survey workflows on Windows. The NPC survey now gets the player key from native player context. Its generated commands use the Python interpreter that ran preparation. Offline NPC joins and Telemetry continuity check host provenance in addition to process, build and source identity. [Portable workflow](workflows/development.md#current-live-workflow-on-physical-windows)

Read-only checks on LEGION, build 1179, PID **33140** returned numeric level candidates for **10 of 10** requested nearby named units. The independent selected-target profile and keyed reader both reported **14** for `u800000009A055920`. Two Telemetry windows replayed **75 distinct source frames** with zero observed A→B→A cycles. NPC preparation produced a bind plan for **11** IDs. An advancing nonce-bound NPC capture and independent UI/API level confirmation are pending. Original evidence is local under `artifacts/physical-portable-legion-9d6b2d5d46/`, `artifacts/physical-portable-checks-legion-554c86f029/` and `artifacts/physical-telemetry-series-legion-99d27a59bb/`.

The portable composite player-state collector also acquired and replayed **six original sources** on the same LEGION epoch, with matching native zone candidates before and after. Restart comparisons require both receipts to come from the same host. Local source is `artifacts/physical-player-state-legion-3cd6d6509b/summary.json` with SHA-256 `A2DE69E67F359E81B993626D36A3F3329FB8C5C5A442AEBF6D277089CE058BF9`.

**2026-11-21, 16:20 EST — durable RR2 handoff written for physical post-patch target/numeric-level continuation.** AMD-DESKTOP verified by local PowerShell; Workbridge 0.16.5-dev. At fresh 16:20 RIFT preflight, **new physical PID 48468**, start ticks **639308923693997448**, HWND **7145554**, exact build 1179 SHA **DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01**. Previous PID 37676 has expired; **new keyed-level native reader still needs first physical acceptance**. Reacquire current nearby unit IDs before testing; preserve WIP and use explicit per-file commits. [Full handoff, exact commands, evidence, owner and blockers](handoff-2026-11-21-1620-native-target-levels.md).

**2026-11-21, ~16:16 EST — new keyed native unit-level reader built and fully offline-tested; live acceptance pending game restart.** After build-1179 selected-target profile acceptance, a fresh AMD-DESKTOP physical preflight reported **RIFT not running**, so no new live level values are claimed. New `CurrentBuildUnitLevelsSampleCommand` and standard `physical_rift.py --read-native unit-levels --unit-keys DECIMAL_CSV` accept up to **12 exact loaded-unit keys**, use the independently recovered 1177/1179 entity/health-owner/alternate-level component path with anchored source and strict owner-type guards, return numeric level candidates **1–1000** or explicit unavailable reasons, and do not alter target selection. The strict Python projection preserves lossless decimal keys and refuses malformed owner/level/source intervals. **8/8** new C# and **7/7** new Python tests passed; full .NET solution **1,953/1,953** and related Python suite **69 passed, 1 symlink skip**. No in-game input, UI reload, process-memory writing or unrelated-file edits. **Actual physical-key level retrieval and independent UI/API verification remain pending** a fresh game process. [Code, CLI and validation](validation/native-keyed-unit-levels-2026-11-21.md).

**2026-11-21, ~16:07 EST — working one-command native selected-target profile with original-source offline replay.** On verified AMD-DESKTOP RIFT 1179 PID **37676**, new `physical_selected_target_profile.py` sequentially brackets exact selected unit ID and entity, native HP/energy/level/XYZ, two independent selected-position samples and a keyed native name, binding all outputs to one process and original SHA receipts. Original `physical-target-profile-20261121-1607-p37676/profile.json` (SHA **2345BB4B...**) retrieved **Argent Glade Guard**, ID **u800000009A0026CE**, HP **522/522**, Energy **100/100**, level **10** and stable XYZ **(6046.1846, 832.3002, 3125.9717)**. New `replay_physical_selected_target_profile.py` independently revalidated all four original native files and source chronology, exit **0**. **53 focused Python tests ran: 52 passed, 1 symlink-privilege skip**. Endpoint identity matches, but intermediate A→B→A changes remain unobserved; all combat and Lua/UI semantics unqualified. No game input/reload/restart/writes, and unrelated WIP preserved. [CLI, evidence and limits](validation/physical-selected-target-profile-2026-11-21.md).

**2026-11-21, ~15:58 EST — selected-target native retrieval restored and live on physical RIFT 1179.** On verified **AMD-DESKTOP** (PID **37676**, start ticks **639308565554559088**, SHA **DF954B79...**), repaired the full C# selected-target reader and exact-build CLI to reuse relocated 1179 manager/health/level/position selectors and owner fingerprint; preserved 1177 behavior and withheld unqualified 1179 legacy name-seed. A fresh native **selected Argent Glade Guard** source returned key **u800000009A0026CE**, HP **522/522**, Energy **100/100**, numeric level **10** (alternate-secondary), XYZ **(6046.1846, 832.3002, 3125.9717)**. Two-sample independent native selected-position reader returned the **same key and XYZ**, and independently keyed native name reader returned **Argent Glade Guard** at the **same entity address**. Standard `physical_rift.py --read-native selected-target` now works; **1,945/1,945** .NET solution tests and **32/32** focused Python tests passed, with zero input/write/reload. This remains **candidate-only**, not independently API/UI reaction, target-change or combat suitability. [Exact original-source hashes, commands and qualifications](validation/physical-selected-target-1179-recovery-2026-11-21.md).

**2026-11-21, ~13:35 EST — nonce-bound NPC map discovery and fresh-bind preparation implemented, negative physical read-only case qualified.** On verified AMD-DESKTOP physical RIFT **1179** PID **37676**, the installed `RiftReader2Casting` 0.5.1 TOC includes `npc_survey.lua`, and installed Lua bytes match RR2 source SHA **045E2191...**. New `npc_survey_live.py --auto-map` uses bounded readable-private-memory discovery without a stale scout seed, validating exact nonce/player/ID and complete physical owner/window before/after; an initial normalized/full target mismatch found in physical preflight was fixed. Subsequent real **2 × 512 MiB** source scans returned **1 raw marker, 0 nonce-bound frames per attempt**, correctly blocking without game input and retaining diagnostic receipts; this does **not** prove addon absence. New `prepare_physical_npc_survey.py` obtains a fresh native nearby-name bundle, confirms actual installed TOC/source, generates a nonce and one explicit `/rr2survey bind` plus capture/join commands. Live preparation produced **7 named IDs** in the later sample, **not activated**. **110/110** focused Python tests passed; original Lua 5.1 producer suite still requires unavailable `lupa`. Live level/relation remains **pending** a new in-game nonce bind and advancing source capture. [Evidence and CLI](reference/physical-nearby-npc-correlation-2026-11-21.md).

**2026-11-21, ~13:13 EST — original-byte NPC API replay and offline native/API nearby-unit correlation implemented.** On verified AMD-DESKTOP, the previously accepted physical RIFT build-1179 nearby source bundle (PID **37676**, SHA **7D43A14D...**) was independently reopened/reprojected, recovering **17 nearby / 15 named** candidate rows. Existing `npc_survey_live.py` now retains the original exact Lua envelope bytes for each advancing source; new `replay_npc_survey.py` independently verifies SHA/nonce/player/sequence/clock/confirmed IDs; new `join_physical_nearby_npc_survey.py` validates original native files and compares both sources by exact unit ID, process, capture time, name and XYZ, withholding API level/relation on disagreement. **47/47** focused cross-source and native unit tests passed, including a synthetic matched level/relation and tamper cases. **No freshly nonce-bound NPC survey was obtained from the live game**, and full Lua5.1 producer tests are blocked by missing `lupa` in Python 3.14. Every result remains candidate-only with no combat/movement authority; no game input, reload, SDK change or memory write occurred. [Code, CLI and qualification](reference/physical-nearby-npc-correlation-2026-11-21.md).

**2026-11-21, ~12:31 EST — read-only native nearby named-unit CLI accepted on physical build 1179.** On verified AMD-DESKTOP RIFT PID **37676**, new `scripts/physical_nearby_units.py` acquires bounded unit positions and a keyed native name batch, reopens exact original files, verifies SHA/owner/self identity and source ordering, and withholds names when an entity changes. New live call examined **342** loaded entries, found **75** position candidates, **17** within **35** horizontal units and **15** readable name candidates (2 unavailable), including 8th Guard Soldier, Sergeant Heilig and Argent Glade Guard. This is **not** hostility/level/attackability or world-instance evidence. **9/9** new and **10/10** existing focused unit tests passed. Zero game input, focus changes, process writes or sibling-repo edits. [Usage and original-source evidence](reference/physical-native-nearby-units-2026-11-21.md).

**2026-11-21, ~12:16 EST — bounded, source-verified target A→B→A observer implemented and read-only physical baseline passed.** Verified AMD-DESKTOP physical RIFT PID **37676** on exact build **1179**. `capture_physical_telemetry_target_series.py --stop-on-aba` can now stop before its bounded 2–6 window limit **only** when independent source-hashed merged Lua frames contain an observed A→B→A; it retains candidate-only semantics, original source artifacts, process/epoch/player/zone gates and optional bounded stale-scope recovery. A fresh 2-window physical run exited **0**, found **91 unique source frames** on epoch **59** with **18 missing sequence numbers**, and correctly reached its window limit with **no selected-target changes** and `earlyStopReason=null`. Five new watcher tests plus existing suites passed **242/242** Telemetry tests; no RIFT input or memory write. Early-stop behavior is **synthetic-tested**, not yet shown during a real A→B→A change. [CLI, evidence and remaining qualification](validation/physical-target-series-2026-11-21.md).

**2026-11-21, ~11:37 EST — source-hashed physical Telemetry recovery now isolates current publisher generation without losing older-epoch evidence.** On verified AMD-DESKTOP, RIFT build **1179**, PID **37676**, a failed 11:31 read-only capture exposed **mixed retained Lua epochs 57 and 58** inside one otherwise plausible scope; the old validator correctly returned exit **2**. The capture now SHA-retains but excludes nonselected-epoch wires, and the independent zone replay verifies excluded bytes, survey session/epoch, exclusion counts and rejection of illegally excluded current-generation frames. New actual build-1179 capture exited **0**, with epoch **58**, **32+29** accepted frames, **42 unique** advancing sequences and native/Lua zone agreement; this run contained **no mixed-epoch exclusions**. A fresh two-window read-only series also passed (**69** unique frames, **21** missing sequences) with opt-in bounded stale-scope rediscovery enabled but **0 actual retries**. All target states were `none`; live A→B→A remains pending. **237/237** focused Telemetry tests passed; no gameplay input, UI reload/restart or client writes. [Root cause, original evidence and limits](validation/physical-telemetry-publisher-generation-recovery-2026-11-21.md).

**2026-11-21, ~11:09 EST — native orientation/actor-matrix copy relationship reproduced on physical build 1179.** On verified AMD-DESKTOP physical RIFT PID **37676**, process start **639308565554559088**, SHA **DF954B79...**, existing read-only orientation and actor-pose readers captured **3+3 stable native samples**. Independent source-hashed offline comparator returned **9/9 float32 raw bits identical** between position secondary matrix at **+0x94** and actor matrix at **+0x398**, candidate angle **−29.097680586°** in both, over **9.9099 s** between captures; actor/position planar residual **0.0**, Y-offset **−0.06**. **22/22** focused pose/orientation tests passed. This corroborates a native copy path on the updated build, **not** actor heading, A/D turn response, or navigation eligibility; no game input or memory write. [Validation](validation/physical-orientation-actor-bitcopy-1179-2026-11-21.md).

**2026-11-21, ~11:04 EST — frame-level native/Lua target continuity replay qualified in physical read-only acquisition.** On verified AMD-DESKTOP physical RIFT 1179 PID **37676**, original source-hashed **3/3** windows and replay passed using publisher epoch **56**. New optional per-frame target replay merges all verified Lua sequences across windows instead of only each window's final target; overlapping sequence SHA/clock/target conflicts fail closed. The new actual run returned **121 distinct observed frames**, source range **28697–28850**, and **33 missing source sequences**, with **zero** selected-target changes observed. Transient selected states and middle-of-capture A→B→A are now detected in synthetic tests; no live A→B→A is claimed. **209/209** focused Python Telemetry tests and targeted diff check passed; no game input, focus change, UI reload, restart, process-memory writes, or external-repo edits. [Original evidence and methods](validation/physical-target-series-2026-11-21.md).

**2026-11-21, ~10:05 EST — three-window native/Lua target-continuity acquisition and replay passed on physical RIFT 1179.** Verified AMD-DESKTOP PID **37676**, exact SHA **DF954B79...**, with no input. New `capture_physical_telemetry_target_series.py` performs bounded same-process source-verified captures from newly located Lua scope; `replay_physical_telemetry_target_series.py` cross-checks each original saved native/Lua source, immutable process/player/zone/epoch/session, hash uniqueness and advancing sequence endpoints. Live **3/3** captures exited **0**, source epoch **55**, terminal sequences **39074→39128→39182**, and matching native/Lua zone candidates. **No selected-target change occurred**, so result is `no-target-continuity-candidate` (not A→B→A). Subsequent original-source cold replay corrected internal sequence coverage: per-capture minimum missing frames **0, 38, 6** (overlaps make these non-additive), without asserting a complete target history. Combined Telemetry suite **201/201** passed; preserved other uncommitted navigation/pose work and sent no game input. [Evidence and CLI](validation/physical-target-series-2026-11-21.md).

**2026-11-21, ~08:45 EST — physical build-1179 map-aware Telemetry scope recovery passed without a cached heap address.** On verified AMD-DESKTOP, physical RIFT PID **37676**, exact game SHA **DF954B79...**, new optional `--auto-scope --discover-scope --include-native-target` used read-only mapped private-memory inspection (512 MiB bounded) to locate candidate publisher windows `0x8000000` and `0xC000000` and selected the truly progressing `0x8000000` survey candidate. The independently guarded native/Lua acquisition exited **0**, saved **50+50** publisher frame occurrences, produced **55 unique advancing Lua sequences**, and matched Silverwood zone-ID candidates. Separate source-hashed target cold replay exited **0** with 55 Lua `none` states and compatible native raw target-zero endpoints, **not** a live A→B→A or verified no-selection assertion. **184/184 focused Python Telemetry regressions passed**; no game input, focus, reload, restart, process write, or sibling project changed. Read-only map scan is bounded (not process-wide proof), and final frame advancement is still mandatory. [Evidence and reproduction](validation/physical-telemetry-map-locator-2026-11-21.md).

**2026-11-20, ~23:31 EST — physical build-1179 native/Lua target bracket now captures and replays on a new RIFT process.** Verified AMD-DESKTOP physical PID **34596**, start ticks **639308249563595623**, exact SHA **DF954B79...**; a read-only `--auto-scope --include-native-target` run returned **exit 0**, with **36+24** Lua frame occurrences, **46 unique sequences / 10 newly advancing pass-2 sequences**, epoch **47**, and Silverwood ID **`z0000000CB7B53FD7`** matching native zone endpoints. The independent native/Lua zone and target cold replays both exit **0**: all **46** unique Lua target states were `none`; both separately source-hashed native target endpoints reported a raw getter zero, classified **`no-target-baseline-candidate`** with **`matching-endpoint-candidates`**, **not** a verified no-selection or live A→B→A. Ignored source `artifacts/physical-telemetry-target-fixed-20261120-2343-p34596/summary.json`, SHA-256 **E2EA783B112262CE4EFFB463F2C059399A2EF5705FAB129D4C83DF184A094B09**. The first new attempt revealed a false `native-zone-read-unavailable` from relative-versus-absolute output comparison despite a valid native report; the second revealed that `player-context` does **not** return the optional `nativeSourceSha256` field. `capture_physical_telemetry_zone.py` now normalizes relative output under the RR2 root and independently SHA-hashes original native target bytes, rejecting any conflicting optional wrapper hash. **121/121** focused Python regressions and owned-file `git diff --check` passed; no gameplay input, focus change, Lua reload, native memory write, restart, or external-repo edit. **Next:** only label live A→B→A after a genuinely observed target change with advancing publisher frames; preserve exact PID/build/source gates and treat the selected heap address as ephemeral.

**2026-11-20, ~07:04 EST — physical build-1179 selected-target correlation workstream advanced, awaiting an advancing target-change window.** New offline-only `scripts/replay_physical_telemetry_target.py` SHA-reopens previously qualified native/Lua zone frame bundles and validates statused Lua `selectionState`/`targetId`/`target.id`, repeated sequences, source player/epoch, and candidate A→B→A runs without assuming user actions. Replayed earlier 06:39 EST positive auto-scoped Lua bundle: **22/22 unique Telemetry frames showed no target**, `no-target-baseline-candidate`, no transitions, ignored receipt `artifacts/physical-telemetry-zone-autoscope-20261120-0640/target-baseline.json` SHA **C976B750B3495F123BF3915E5755A6046DEAC9BC8AE0268213F55A6D71AE9B8C**. Optional `--include-native-target` in the existing Telemetry capture now obtains two exact-owner, SHA-pinned one-shot native `player-context` target snapshots around newly acquired Lua passes; successful captures additionally require independent target replay, reporting matching/different/unavailable endpoints rather than equating a raw native zero getter with proven no-selection. Two real optional live attempts on AMD-DESKTOP PID **22532**, same 1179 build and player, successfully read both native target endpoints (raw zero), but copied Lua publisher frames **failed advancement**, correctly returned exit **2** / `unqualified` instead of claiming an A→B→A or native/Lua target agreement. Their ignored summaries SHA **693F26ED794E819E64AC40A7EDD78FABFDDA8DEE28D7B6647B67F4EA496F140E** and **7931B014B039EE94AC9A3697B034D6672A11C2A312177C90C18BAB539ADB97C5**. **104/104 focused** and **252/252 composite** Python regressions passed, including synthetic-only A→B→A and tamper/identity/reversal tests. No game input, focus, memory writes, UI reload or restart. **Next:** manual/observed A→B→A selection while publisher frames advance, then run the same source-gated capture and replay. [Evidence, commands, constraints](validation/native-lua-target-bridge-2026-11-20.md).


**2026-11-20, ~06:41 EST — auto-discovery of current Telemetry publisher scope passed physical build-1179 validation.** RR2's `capture_physical_telemetry_zone.py --auto-scope --scope-count 6` now source-pins the current AMD-DESKTOP physical PID/build/player/zone, conducts a bounded, read-only exact-player source-clock/epoch **survey before** the timed native→Lua→native capture, chooses a candidate current-epoch region, then requires **newly advancing**, source-hashed Telemetry frames and independent offline replay before returning success. Live physical RIFT PID **22532**, exact build SHA **DF954B79...**, 384 MiB scanned in six 64-MiB windows; automatically selected **`0x1B000000`**, independently acquired **19+22** Lua frame occurrences with **22 unique sequences / 3 newly advancing pass-2 frames**, Lua epoch **40**, Atank ID `u035400012FA2D207`, Silverwood zone ID `z0000000CB7B53FD7` agreeing with both native endpoints in **2.0156 s** host capture window. Physical command and separate cold replay both exit **0** with `matching-candidates`. Ignored raw source `artifacts/physical-telemetry-zone-autoscope-20261120-0640/summary.json` SHA **CEDC593AED367B4FB642B860E6095AECF5E4A28B38E266362E1E987A24FABF6A**; survey SHA **B0B4AF838054820397601CC8D44750B44C11B344A89BA5CFEEC2245BA66090AE**, independent replay SHA **48F54C729F3CDAE845CF2BCCF7BABB3DB1951ACC98B96D30BC37CBA73F88ED95**. **64/64 focused** auto-scope/replay tests, **167/167 wider Python** regressions passed. This removes the manual heap-address prerequisite in tested conditions, **not** producer authentication, atomicity, active zone transitions, world-instance identity, movement/route clearance or host-to-Lua clock synchronization. No game input, focus, reload, writes or restart. [Evidence and CLI](validation/telemetry-zone-auto-scope-2026-11-20.md).


**2026-11-20, ~06:10 EST — current RIFT-1179 native zone ID independently corroborated by advancing Telemetry Lua API frames.** On machine-local verified AMD-DESKTOP physical RIFT PID **22532**, start **639307475284776509**, exact SHA **DF954B79...**, a source-hashed *independent* Telemetry `RIFTTLM1` addon publisher was found in process memory and bracketed with two fresh guarded RR2 native `zone-context` reads. **Both native endpoints and all decoded publisher frames agreed on `z0000000CB7B53FD7` (Lua zone name `Silverwood`) for Atank `u035400012FA2D207`.** The initial 0.9306-second host capture retained 9+10 Lua frame occurrences/10 distinct source sequences (one new in pass 2); a new standalone CLI `capture_physical_telemetry_zone.py` independently reproduced the result on the active epoch-40 memory scope with **50+50 source-hashed frames, 52 unique sequences, two new advancing pass-2 source sequences** and a **2.2089-second** native→Lua→native host bracket. The separate offline-only `replay_physical_telemetry_zone.py` reopened original native and Lua bytes, verified hashes, exact PID/start/build/player, advancing generation/clock, zone string, name, source age and ordered UTC acquisition, and returned **`matching-candidates`** on both real captures. First ignored evidence SHA **ACD0E3BF116372C543E8BB4DFBF5B9DC27BB5E265BAFE25832D2C3D61EEECD28**; reusable CLI capture SHA **749A3EC6880DB63B7C3A15E18C0C4E9510180F0EC53087B78E038E443C53A3B8**, independently replayed output SHA **C18CD3A607AFF09AD126880646AC0160D9F6EC241EA9DBD12AF8D59E31939CC6**. Wrong-scope scans correctly produced no frames or old epoch-39 frames and did **not** claim success. **P1 independent Lua zone candidate agreement is now positive in the current physical client**, but frame clock vs UTC, atomicity, world-instance uniqueness, source authentication, changed-zone causation and navigation authority remain unqualified. No game input, UI reload, process-memory write or restart. **169/169** combined focused Python tests and diff checks passed. [Evidence and CLI usage](validation/physical-telemetry-zone-1179-independent-api-2026-11-20.md).


**2026-11-20, ~05:38 EST — physical RIFT build-1179 RR2A1 Lua/native XYZ agreement observed with advancing frames.** On independently verified AMD-DESKTOP PID **22532**, start ticks **639307475284776509**, exact 1179 SHA **DF954B79...**, the older 1177-only context/XYZ bracket and offline projector were restored for the *two explicit exact-build SHAs*. The existing unbound RR2A1 memory scanner now accepts an optional canonical `--start-address` scoped to the current process (no stale address reuse). A broad 256 MiB pass had correctly refused anomalous retained Lua sequence **30849** with a backwards source clock. A fresh focused 64 MiB two-pass scan at **`0x13000000`** succeeded **exit 0**: source-verified **8+8** RR2A1 snapshots, **8+2 newly advancing** after excluding six overlap frames, seq **7058–7069→7070–7071**, Lua epoch **1**, player **`u035400012FA2D207`**. Lua XYZ **(6032.819824, 832.440002, 3141.679932)** matched native XYZ **(6032.8154, 832.4444, 3141.68)** within **0.0045** each axis, `coordinateAgreementScreen=consistent`; independent SHA-pinned cold offline replay also passed. Original ignored source `artifacts/physical-rr2a1-1179-20261120-0537-scope/summary.json` SHA **EF25D7DE61192EA10A5D57CF705C53536DFE499101A3CE8E9AFD25BCF5DC228F**, independent replay SHA **909FD4DC5FF5E1F7DB27D2C0FC641D66ACADB8CED435DDCAAF43D0053EE23583**. Separate focused RR2R1 *zone* search (128 MiB total) yielded **0** markers and **0** copied reference frames; nonce-bound Lua zone agreement still outstanding. **This validates advancing unbound RR2A1 Lua/native XYZ candidate correlation**, not nonce-authenticated zone, movement causality, world identity or passive instantaneous freshness. No game input, focus, UI reload or restart. **134/134** combined focused Python regressions and `git diff --check` passed. [Exact physical evidence, restrictions and commands](validation/physical-rr2a1-1179-live-correlation-2026-11-20.md).


**2026-11-20, ~00:16 EST — another independent physical 1179 process-epoch check passed.** Read-only AMD-DESKTOP PID **22532**, start ticks **639307475284776509**, SHA **DF954B79...**, produced a fresh six-source `--include-stats --include-zone` bundle (exit 0, saved `artifacts/physical-state-postrestart-20261120-0015/summary.json`, SHA **42A977A925141AA953D3216D32BEADEE018786A8FD9E077BA573E9256FBAC1B0**). Strict saved-source comparison against earlier separate PID **42656** (start **639307365692952544**) exited 0 with `matching-id-candidates`: both zone brackets matched `z0000000CB7B53FD7` / raw key **12**, player key **239816685251645959**, native XYZ **(6032.8154, 832.4444, 3141.68)** and HP **18208/18208**. This shows exact-build native candidate repeatability across distinct process epochs, **not** continuous world identity, passive freshness, user-caused transition, independent Lua zone agreement or navigation clearance. No RR2 game input or restart. [New evidence](validation/rr2r1-zone-1179-2026-11-20.md#second-restarted-process-native-comparison--0015-est).


**2026-11-20, ~00:13 EST — build-1179 physical RR2R1 reference discovery and offline native/Lua zone correlation prepared.** Existing RR2 addon reference frame already publishes `Inspect.Unit.Detail(...).zone` via a nonce-bound `RR2R1` stream; installed `reference.lua` and `main.lua` match repo hashes. The existing generic read-only `.NET` prefix scout is build-independent, so `scripts/probe_physical_rr2r1.py` now admits exactly 1177 and 1179 and pins all requests/receipts to the selected SHA/epoch. `inspect_typed_resource.py --resource zone --session-id NONCE` now strictly extracts the RR2R1 zone field, refusing historical mode; new `correlate_native_zone_rr2r1.py` refuses mismatched PID/start/build/player/module, noncanonical zone IDs and captures outside a strict 100 ns-preserving bounded UTC gap. **105/105** focused Python tests and diff checks passed; the comparison CLI smoke test passed. On freshly verified AMD-DESKTOP physical PID **22532** (started 23:58:48 EST Nov 19), exact 1179 SHA **DF954B79...**, a live two-pass bounded native scout examined **128 MiB**, found one `prefix-not-plausible` marker and **zero copied RR2R1 frames**, thus **no current Lua/API agreement**. Ignored scan `artifacts/rr2r1-1179-probe-20261120-0005/summary.json` SHA **EF38087BA3A32942876B355D29FE19CC79DF7445F680760FEEE25A2258935B42**. A fresh manual `/rr2bind` session nonce and advancing genuine frames are still required; no game input/reload/deploy/memory write was performed. [Exact evidence and acceptance instructions](validation/rr2r1-zone-1179-2026-11-20.md).


**2026-11-19, ~22:35 EST — build-1179 native readers recovered in a newly restarted physical process on AMD-DESKTOP.** Machine-local physical RIFT PID **42656**, start ticks **639307365692952544**, exact 1179 SHA **DF954B79...**, HWND **18551026** (different from November 18 PID **77980**). Fresh no-input six-source `collect_physical_player_state.py --include-stats --include-zone` completed exit **0** with stable key **239816685251645959** (Atank), HP **18208/18208**, resource kind **1**, 20 selected ordinary/unbuffed stat fields, XYZ **(6032.8154, 832.4444, 3141.68)** and matching typed zone-ID endpoints **`z0000000CB7B53FD7`** (raw key **12**), world instance unavailable. New `selected-position` **2/2** and `facing --include-target` **2/2** correctly returned no target with no stale target position. SHA-pinned composite output `artifacts/physical-state-postrestart-20261119-2226/summary.json` SHA **86377B46299E1DBBB4BB14B925C698840BBF10FB596B93218713E230B51AFB89**. The offline replay now admits and strictly revalidates optional zone-bracket sources; the cross-epoch comparator successfully replayed both November 18/19 summaries and reported **different zone-ID candidates** between distinct processes without claiming world transition. **161/161** focused Python tests passed; no RR2 game input, focus/reload, restart or memory write. **Outstanding:** independent live Lua zone agreement, controlled A→B→A freshness, positive Mana/Energy samples and action causality. [Evidence, commands and limits](validation/physical-1179-postrestart-2026-11-19.md).


**2026-11-18, ~16:38 EST — same-process selected-target change and current three-reader agreement.** Read-only physical RIFT 1179 PID **77980**, process-start **639305214834918403**, SHA **DF954B79...**, self **239816685251645959**: prior 08:40 EST native target-name key **9223372039555954076** / raw **Olivia Heln** versus 16:34 EST key **9223372039304260624** / raw **Cabalist Elsu**. New guarded native `selected-position` **2/2**, target-name **1/1**, and `facing --include-target` **2/2** agreed on the new key; facing and selected-position target XYZ **(7450.5947, 886.3292, 3047.1370)** matched with **0.0** difference at saved precision. The four SHA-hashed saved sources replayed with exact same process/start/build/module/player identity; offline comparison exited **0** with `changed-selected-target-candidates`. This verifies a **cross-time raw target candidate change**, **not** controlled A→B→A, API name equivalence, subsecond freshness, camera pixel match or restart. No RR2 gameplay input. [Evidence and limits](validation/target-change-same-process-2026-11-18.md).


**2026-11-18, ~16:29 EST — guarded physical player-state zone bracket recovered on build 1179.** `scripts/collect_physical_player_state.py --include-zone` now samples `zone-context` before and after the existing owner-pinned player-context/position/vitals (and optional stats) reads. A changed/unavailable ID, mismatched source hash, PID/epoch/build/module/player or backwards zone timestamp blocks the combined summary; no-flag behavior is unchanged. **94/94** focused Python tests and `git diff --check` passed. Fresh read-only AMD-DESKTOP physical PID **77980**, start ticks **639305214834918403**, SHA **DF954B79...** completed exit **0** with player **Atank**, HP **18208/18208**, position **(7452.0957, 886.4349, 3048.7134)**, and both zone endpoints `z487C9102D2EA79BE` (raw key **1216123138**), `matching-candidates`, `worldInstanceStatus=unavailable`. Ignored output `artifacts/physical-state-zonebracket-20261118-1629/summary.json`, SHA **4FD29439811D5A0417403260A1E370EF6E29B7D97E97C157AFAFC70A5B1A3E57**; five individually hashed native sources retained. **Not** atomic, Lua/API-matched, independently passive-fresh, map-clearance- or restart-qualified; no game input. [Milestone and usage](validation/physical-player-state-zone-bracket-2026-11-18.md).


**2026-11-18, ~16:16 EST — positive build-1179 same-process zone-state change observed and independently replayed.** Fresh read-only physical RIFT PID **77980**, start **639305214834918403**, SHA **DF954B79...**, Atank key **239816685251645959** returned raw zone key **1216123138**, child **650763347**, derived **`z487C9102D2EA79BE`** at 16:14:42 EST (source `artifacts/physical-native-zone-context-387e2412cf954611b7930886a71ee1a2.json`, SHA **37F33626651081FCF0BE6B84F30C3CCEFA22623A33DAC9200E90D820FC8DB33F**). Its earlier *same-process* 11:06:41 EST source reported raw key **12**, child **1830661357**, ID candidate **`z0000000CB7B53FD7`**. Saved-source SHA, process/start/build/module/player cross-check and existing `save_physical_route_view._compare_zone_context` all passed, returning **`changed-candidates`**; no action was sent to the game. The new zone candidate agrees with earlier historical Telemetry Lua API `Sanctum` ID from a different 1177 session, but same-moment 1179 API corroboration and exact transition timing remain unavailable. [Sources and qualification boundaries](validation/zone-api-cross-source-2026-11-18.md).

**2026-11-18, ~16:11 EST — P1 zone API cross-source audit.** Historical RR2 native build-1177 zone ID `z487C9102D2EA79BE` (November 12) matches the *independent Lua-backed* Telemetry v0.5.0 `player.zone.id` and player Unit.Detail zone (`Sanctum`, November 15) for the same exact player key, **but different process epochs**. The recovered build-1179 native candidate `z0000000CB7B53FD7` still requires same-session Lua/API agreement. A fresh Telemetry `snapshot --wait 8000` on AMD-DESKTOP exited 0 with **unavailable**, explaining `Unsupported RIFT build DF954B79...` before player API binding; RR2 separately verified current physical PID 77980, start ticks, and installed SHA. No Telemetry/RRE code changes, game input or restart. **Next:** independently qualify Telemetry's build-1179 native binder in its own repository or acquire same-session direct Lua zone ID, then compare fresh sources. [Evidence and next steps](validation/zone-api-cross-source-2026-11-18.md).

**2026-11-18, ~11:39 EST — offline build-1179 report checks (AMD-DESKTOP).** `79d40f5` tightened native context report admission; `cf8700d` enforces strict validation for fresh native resource reports while preserving historical replay as reported-only evidence. Focused checks passed: 1,495 .NET tests and 211 Python tests. These checks add no new live evidence. P1 remains: compare the zone ID with an independent same-player Lua reading; verify target freshness across a user-performed A → B → A switch; obtain positive kind-3 Mana and kind-4 Energy samples; and verify durability after a separately authorized whole-game restart.

**November 18, ~11:07 EST — postpatch zone-ID candidate path now positively recovered on physical RIFT 1179.** SHA-pinned old/new executable analysis independently verified the 1179 name-child vtable **0x28067F8**, getter **0x1711C10**, descriptor global **0x3428D50** → descriptor vtable **0x2810E50** → method **0x17360A0**, and patched zone producer **0x135A410** reading record `+0x1F0`, testing child type `0x1E17`, loading child key `+0x18`, and preserving double-hash arithmetic with `0x7A6F656E`. The exact-build C# zone reader only derives `zoneIdCandidate` when the outer record is descriptor-checked and child is either **strictly null** or fully type-checked; unknown child withholds ID. The Python projection independently recomputes the exact candidate ID and rejects wrong SHA, stale/inconsistent evidence, fabricated outer/child pointer geometry, mismatched suffix/hash and wrongly qualified states. **69/69 .NET zone**, **63/63 Python** focused tests passed; Debug Live build **0 errors/warnings**. Machine-local verified **AMD-DESKTOP** physical RIFT PID **77980**, start **639305214834918403**, exact build SHA **DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01**. Two independent no-input physical acquisitions both exited 0; the latest returned raw zone key **12**, child key **1830661357**, `type-0073-candidate`, `type-1e17-raw-candidate`, `outerVtableCandidate=true`, derived **`z0000000CB7B53FD7`**, **63.9192 ms**, explicit `worldInstanceStatus=unavailable`. Latest ignored source `artifacts/physical-native-zone-context-2881c914ecf44a64ab3302c61eb08bea.json` SHA **DBE107BC48A9574F6C16232BDA8C6B91B4FA92ABE7B6A7284539E25835670FF9**; earlier positive `artifacts/physical-native-zone-context-a0bacd94445846dba7c1f9325751f5cf.json` SHA **1CBA06A2339015356EE50815A0316DF84E5EAED2ECF83563F05FD6E1659FA520**. **This is an exact-build, owner-bound native derived ID candidate, not independently verified public RIFT API zone identity, world-instance uniqueness, changed-zone behavior or full-game restart durability.** No game input, foreground change or process-memory write. Next: one bounded independent Lua/UI same-player zone comparison under user-selected state, then changed-zone and whole-game restart qualification when specifically authorized.


**November 18, ~10:57 EST — build-1179 outer zone descriptor recovered and positively matched on physical RIFT.** SHA-pinned offline vtable/constructor, getter-to-initializer and RIP-relative evidence independently relocated outer-zone type at vtable **0x2B37EA8**, getter **0x1E7F180**, descriptor global **0x3521D90** → vtable **0x2B3FD98** → +8 method **0x1EA56A0**. Exact-1179 `sample-current-zone-seed` now emits `type-0073-candidate` only after all relevant owner/type checks; child and zone ID remain explicitly unverified/unavailable. An independent high-level review caught and fixed (1) Python wrapper admission of a synthetic forged 1179 ID/unknown build and (2) insufficient patched module size for descriptor bytes; updated min **0x3521D98**. A first physical sample was refused as `invalid-native-reader-report` solely because its new C# qualification text diverged from the Python parser; a focused parser fix, saved-source replay and fresh physical retry resolved that blocker without loosening ID refusal. Final **30/30** focused .NET tests, **15/15** focused Python tests, Debug Live build **0 warnings/errors**. Fresh physical AMD-DESKTOP PID **77980**, start ticks **639305214834918403**, exact 1179 SHA **DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01** returned exit **0**, rawZoneKey **12**, `type-0073-candidate`, `outerVtableCandidate=true`, `childStatus=unverified-type`, null zone ID, **64.9144 ms**. Ignored report `artifacts/physical-native-zone-context-31c3983779a5402d9c4ae3e7a683250c.json` SHA **75C55872A5B020ABB21F3760A9A2E4F4A8D4CC35FC3B9E99EBC6406035607CAF**. No game input or focus change. A separate SHA-pinned offline comparison has since found the relocated child descriptor and matching producer arithmetic, but **has not yet been integrated**; next incremental recovery is a guarded candidate-only child/ID path with focused and physical acceptance, never a claimed public API/world-instance ID.


**November 18, ~10:45 EST — first physical build-1179 zone-cache candidate acquired; public zone ID intentionally withheld.** SHA-verified archived build-1177 versus installed build-1179 disassembly located provider `0x33803B8`, registry `0x33843D8`, and strong outer vtable `0x2B37EA8` / getter `0x1E7F180`: three old/new constructor LEA pairs correspond (`0x1E85253→0x1E8AA83`, `0x1E854E2→0x1E8AD12`, `0x1E8885F→0x1E8DDCF`). The updated outer descriptor global and its type chain remain unresolved, so the exact-SHA dual-build `sample-current-zone-seed` implementation preserves 1177 typed output but on 1179 returns only owner-checked raw zone/cache diagnostics with `zoneIdCandidate=null` and `childStatus=unverified-type`. The CLI and physical wrapper admit exact 1179 SHA and preserve independent source/epoch checks. Focused **26/26 .NET zone/lease** and **13/13 Python zone wrapper** tests passed; Debug Live build **0 warnings/errors**. Machine-local PowerShell verified **AMD-DESKTOP**. Fresh read-only physical PID **77980**, start ticks **639305214834918403**, exact SHA **DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01** succeeded exit **0**: self key **239816685251645959**, raw zone key **12**, selector **113**, TLS index **20**, cache record present, `outerVtableCandidate=true`, acquisition **64.1844 ms**, typed zone ID unavailable. Ignored source `artifacts/physical-native-zone-context-937c1567303e49a58568ae22c64b58fb.json` SHA-256 **9AB20386AB6689FC610B74F7C618978BECB3625252810924AB329AF7CDB1E1D8**. This is same-process candidate evidence, **not** zone-ID/API equality, changed-state freshness, world-instance identity or whole-game restart durability. No game input/focus change. **Next:** independently resolve patched outer descriptor and child route before promoting the typed zone ID.


**November 18, ~08:40 EST — build-1179 raw selected-target and explicit-unit template names restored and physically observed.** Archived exact-SHA pre/post sources pinned the 1179 entity/template, provider/TLS, cache/hash lookup, initialized record and child type guards, localization mode and formatting flag. The standalone native selected-target and explicit-unit C# commands now admit only exact old/new builds, return **raw fallback text/localization key as cache candidates** on 1179 with `dictionaryStatus=not-acquired-raw-only`, and preserve historical 1177 optional dictionary behavior. Focused **16/16** .NET and **18/18** Python tests passed; Debug Live build had **0 warnings/errors**. The Python physical wrapper was separately updated to admit `target-name` and `unit-names` only with exact 1179 SHA, to reject missing/false dictionary marker on patched target-name, and the native CLI argument dispatcher was fixed to accept `--sha256` (an initial live invocation correctly failed before that fix). Physical AMD-DESKTOP PID 77980/start/build validation then succeeded for `target-name` and `unit-names` (both exit **0**), yielding the same target key **9223372039555954076**, template key **1575081882**, localization key **1913728573**, and raw fallback name **Olivia Heln**. Ignored source reports `artifacts/physical-native-target-name-dcdbffa57acf49618501569dd978a045.json` SHA **3E4F6C15C6AB87EFE9CC774A0047395A2E1C3767200152D979C949CDD99E80B9** and `artifacts/physical-native-unit-names-1f79908c5c6c4e078c28ca239b3f1a61.json` SHA **84344B89F7F3035398A33D9432E2C3022155C122BDC5A7558483B60A1044477F**. The same underlying name-cache implementation backs both reads: agreement corroborates repeatability, **not** independent Lua/UI name semantics, dictionary localization, freshness after a target change or full-game restart. No gameplay input/focus change. Native source commit `f3a8b45`.

**November 18, ~08:15 EST — build-1179 type-guarded Energy candidate restored and physically refused on wrong kind.** Archived SHA-verified 1177/1179 sources independently pinned patched Energy getter RVA **0x133F290**, resolver **0x232D9A0** checking literal type **0x072B**, record vtable **0x2D235D0**, descriptor thunk **0x23214C0**, initializer **0x233D230**, singleton **0x35C1E10**, descriptor vtable **0x2D30970**, +8 getter **0x234C020** and helper **0x2342950**; the new seed/type derivation is source-pinned, not assumed to share Mana deltas. The existing exact-build composite vitals reader now returns a guarded **kind-4 Energy candidate** only for consistent owner/record/type/revision/clock, preserving the 1177, HP and kind-3 Mana paths. The focused fake-memory Energy case yielded **73/100** and **77/77** .NET tests passed; code commit `6b00fcf`. A fresh read-only physical AMD-DESKTOP PID 77980/build-1179 burst succeeded **2/2** with HP **18208/18208** and resource kind **1**, correctly refusing Mana as `not-mana-kind-three` and Energy as `not-energy-kind-four`; report `artifacts/physical-native-vitals-0bedc620ab1c4ee7a56f1705ba6364ff.json`, source SHA-256 **8F2F1D20DBEF3C27FCD3F6109E6F1EABADD17FE0731B01E073B136C02C5FBBA1**. No positive live kind-4 Energy, independent API agreement, changed-state freshness or full-game restart was established. No gameplay input or focus change.

**November 18, ~08:01 EST — first positive physical 1179 facing + selected-target projection read succeeded after guarded repair.** On the same verified AMD-DESKTOP physical PID **77980**, epoch and exact build SHA, standalone `scripts/physical_rift.py --expected-host AMD-DESKTOP --physical-pid 77980 --read-native facing --include-target --samples 2 --interval-ms 100` exited **0** with **2/2** owner/camera-guarded samples. It returned `selectedTargetProjectionCandidate.status=candidate` with target key **9223372039555954076**, XYZ **(6578.8496094,839.8178101,2783.1381836)**, agreeing with the separately acquired immediate preceding `selected-position` sample (same target key and XYZ), normalized screenshot point **(0.5984174201,0.4330309884)** inside viewport, target range **14.83123** native units, signed body-to-target angle **-21.62016°**, acquisition interval **0.3688 ms**, and `cameraStableCandidate=true`. The independently read self position was **(6593.1635742,842.8092041,2780.6628418)**; `movementEligible=false` and heading remained unqualified. Ignored source `artifacts/physical-native-facing-348d50f8c9734843affd17677e7ab9da.json`, SHA-256 **2B26840C817CAD52555666BBB8B4D63C885A8898420265A9713C6165F3D6563E**. This validates a positive same-build native target-pair/projection path in the current physical session; it does **not** independently verify gameplay target semantics, screenshot pixel agreement, occlusion, change-after-target-switch, or process restart durability. No gameplay input or foreground change was sent.

**November 18, ~07:59 EST — exact-build 1179 kind-3 Mana candidate restored, with live wrong-kind refusal.** Verified archived 1177/1179 executable hashes and bounded code signatures relocated Mana getter `0x133DD10→0x133DCE0`, resolver `0x1CDC680→0x1CE2DC0` with literal kind/type `0x072A`, record vtable `0x2A867D0`, descriptor thunk `0x1CDC630`, initializer `0x1CF10A0`, singleton `0x34EB3E0`, descriptor vtable `0x2A8DBA8`, type getter `0x1D00140` and helper `0x1CF6A50`. The existing composite native vitals reader now admits a **candidate-only** postpatch Mana field strictly on expected resource kind **3** with record/type/owner/revision/clock checks; unchanged 1177 path and independent HP survive refusals. Fake-memory test reported candidate Mana **2071/3980**; **66/66** focused .NET tests passed. A fresh no-input physical AMD-DESKTOP PID 77980/build-1179 two-sample vitals run completed **2/2**, kept HP **18208/18208**, observed raw kind **1** twice, and correctly withheld Mana as `not-mana-kind-three`; Energy remains `postpatch-energy-type-unqualified`. Evidence `artifacts/physical-native-vitals-4994635cb54e4b20b52230f2957f8fdb.json` (source SHA **22C080095E9BD5134BF546B885DC44CE0DA7170A9F5E90145373DC26F76D553A**). Live kind-3 Mana, Lua agreement, changed-resource state and game-restart durability remain unverified. Code commit `4c82cce`.

**November 18, ~07:50 EST — build-1179 guarded facing/selected-target pairing restored.** Exact-SHA standalone `facing --include-target` now delegates its patched selected-target leg through the restored reader without bypassing independently bracketed self XYZ, monotonic timing, selection/context/owner checks or inner/outer camera agreement. Historical 1177 and `facing-stream` remain unchanged. Focused **87/87** .NET and **4/4** Python tests passed. A fresh no-input physical read with current Atank **no target** returned **2/2 complete**, retaining the facing/camera fields and correctly exposing `selectedTargetProjectionCandidate=unavailable` / `targetStatus=no-target`, not a false position; artifact `artifacts/physical-native-facing-13661d89513e4119814793ab2ad69b16.json`. A positive live target projection and restart durability remain pending; no gameplay input or focus change. Code commit `d1111a4`, already pushed.

## November 18, ~07:39 EST — postpatch physical build-1179 read-only recovery check and cross-day replay.

On machine-local PowerShell-verified **AMD-DESKTOP**, physical RIFT PID **77980**, start ticks **639305214834918403**, installed `rift_x64.exe` SHA-256 **DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01**, existing `scripts/physical_rift.py` completed six independent no-input native workflows: position (2/2, **6596.1714, 840.8988, 2784.7249**), vitals (2/2, HP **18208/18208**, raw resource kind **1**, Mana/Energy explicitly unavailable), selected-position (2/2, correct **no-target** with fallback key zero), facing (2/2, body bearing **-62.1348°**, optical camera candidate available), player-context (2/2, level **45** Warrior candidate, target getter zero), and 20-stat retrieval (**20 selectors / 40 raw values**). Separately the existing published 1179 C# `sample-power` completed **2/2** at **100/100** with advancing game clock and `player-power-DF954B79-v1`; report `artifacts/physical-native-power-1179-20261118-regression-a.json`, SHA-256 **58DD4DB9409ED39FAC3C766D7586B557502D29C63BE6DF1743B80506A49727FA**. Focused native admission/replay Python tests passed **45/45** with exit 0.

A fresh no-input four-source composite (`artifacts/physical-state-6ea6873023f548c18c674900357d4dc9/summary.json`) completed and its independent offline replay against November 17's retained `artifacts/physical-state-d1e24e267cc544b58dc437828467c9df/summary.json` passed: same process/start/build/self key, **+5921.3052 X / -9.7517 Y / +2429.97243 Z**, planar position difference **6400.5173**, HP change **0**, and **0/40** raw stats changed. This demonstrates differing cross-day native XYZ observations, **not** independently confirmed live movement causality, bounded freshness, Lua field equivalence, changed-resource semantics, game restart durability, or target-switch qualification. Today's target was absent; combined `facing --include-target` remains gated pending preservation of the historical paired timing/self/selection/camera evidence. No game input, foreground change, game restart, or tracked reader code edits were made for these observations.

**November 17, ~17:36 EST — normal 1179 Live nativePower publication end-to-end smoke passed; terminal provenance bug fixed.** A separate framework-dependent Release publish in ignored `artifacts/power-live-smoke-20261117-1732/app` used its own eight-second JSON configuration (1 MiB scan budget, two-second scan limit, five-second freshness timeout, local output only, delivery disabled); no installed reader config or gameplay was touched. First exact 1179 run published **11 fresh 100/100 Power snapshots**, then a correct null-on-termination but **wrong historical recipe**; this exposed a provenance bug. `LivePowerRead.Unavailable` now supports exact-build recipe selection, `Present()` keeps it for an unavailable observation, and `Program.CreateTerminationSnapshot` passes the known exact target SHA. A second normal run published **10 fresh 100/100 observations** from verified physical AMD-DESKTOP RIFT PID 77980 with `player-power-DF954B79-v1`, exited code 0, and published **unavailable/null Power with the same 1179 recipe** on termination. Ignored terminal evidence `artifacts/power-live-smoke-20261117-1732/latest.json`, SHA-256 `EAF941034268456B5108EB1CCB98180516CD7CBA0834AA56A036B45DF29423BF`; pre-fix terminal SHA `77BB59273B063D29BEA2E0433E1F52DD8C97935E8CDFF484275FBB44DAC6CEFC`. Focused **5/5** Live tests and the full **1,442/1,442** Live regression suite passed; Release build had **0 warnings/errors**. This verifies normal local JSON emission and clearing without claiming changed-state/Lua agreement, real delivery, or game restart. No RIFT input/focus change. The unavailable-publication path also carries a retained tracker build SHA when a previously attached RIFT target disappears; this fallback is code-verified but was not exercised by forcing a game exit.

**November 17, ~17:22 EST — Warrior Power native reader restored and physically verified on exact RIFT 1179.** Historical native Power code was reused after SHA-pinned offline comparison independently relocated player system root `0x32E0200→0x3373BA0`, component/wrapper/record vtables `0x2648E90/0x27184F0/0x2B378D8→0x26BE1B0/0x278DB40/0x2BCF4F0`, getter `0x13276C0→0x133D190`, game clock `0x335A0E0→0x33EDA70`, and getter-referenced float32 scale `0x2649B94→0x26BEEB4` (bits `BC23D70A`). All three object vtables have independent old/new function-slot fingerprints; the scale/clock are pinned by new getter RIP-references, not guessed adjacent bytes. A fresh no-input, read-only exact-PID 77980/start ticks 639305214834918403/SHA `DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01` three-sample C# `sample-power --sha256` completed **3/3** with 100/100 Power candidates, matching wrapper/record sequence 23 and a running clock; a separate SHA/epoch-gated passive read observed raw resource kind 1; ignored report `artifacts/physical-native-power-1179-20261117-1722est.json` SHA-256 `92656160B01520AF0215E1900A27D5D34EF720E8ED973D83577ED87F3EE31CDA`. The normal `nativePower` Live output now permits only historical `7C356C9D...` or newly pinned 1179 SHA and publishes the build-specific recipe; other builds fail closed. Focused **19/19 Application** and **5/5 Live** tests passed; full regressions **445/445 Application** and **1,442/1,442 Live** passed, with Release build **0 warnings/errors**. This validates exact-build structure and stable static values, **not changed-state / Lua agreement / full-game restart on 1179**, and no input/focus change occurred.

**November 17, ~17:11 EST — optional four-source 1179 player-state capture and independent replay restored.** After the separately SHA-pinned 1179 native stats reader passed real physical validation, the existing opt-in `collect_physical_player_state.py --include-stats` and offline `replay_physical_player_state.py` now admit four sequential sources (player context, XYZ position, HP/resource-kind, and 20-stat one-shot) on exact builds 1177 or 1179. Their existing process-start, executable SHA, self-key, module, source-byte SHA, source projection, HP burst and timestamp guards remain; a mixed-build stats source is still rejected. On verified physical AMD-DESKTOP PID 77980/start ticks 639305214834918403/build SHA `DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01`, a new **no-input** 2-sample composite with opt-in stats completed, ignored `artifacts/physical-state-d1e24e267cc544b58dc437828467c9df/summary.json`. It returned Atank self key 239816685251645959, level 45 Warrior candidate, XYZ (674.8662,850.6505,354.75247), **HP 18208/18208**, raw resource kind 1 twice, 20 mapped stats / 40 ordinary-unbuffed raw candidates, Mana/Energy explicitly unavailable. Independent offline four-source replay **passed**, summary SHA `7281CFCE890CCCAC7175DDF090DEDFF3B1473566B1384819E699DF312D0E259F`; **59/59** combined Python tests and **107/107** related admission/selection/composite tests passed. Both four-source source hashes and projected values are retained, but the capture is sequential, **not atomic**; stats remain candidates, not independent API-equal gameplay values or changed-state/restart proof. No gameplay input/focus change.

**November 17, ~17:08 EST — native 20-stat reader restored and verified on physical RIFT 1179 (read-only).** The exact SHA-verified 1177/1179 executable pair revealed the postpatch 84-slot stat selector-map global `0x33E3AE8→0x33F52A8` through at least three independent RIP-reference pairs, along with already verified player-system `0x33623E0→0x3373BA0`, HP selector `0x2F57850→0x2F68850`, player-owner vptr/getter `0x2927448/0x19D21E0→0x2933218/0x19D2020`, and stat/HP record vtable/getter/descriptor tuple reused from the restored HP reader. `CurrentBuildStatsSampleCommand` now selects SHA-pinned read leases/sessions and build-specific constants while preserving all historical 1177 owner/record checks; the patched owner uses the existing verified vptr+getter path because its old descriptor tuple is *not* independently relocated. `NativeCommandRunner` and `physical_rift.py` admit the exact 1179 SHA for `sample-current-stats` only; a missing `--sha256` CLI allowlist and the wrapper's Debug-binary target were caught and fixed before successful capture. A no-input exact-PID 77980/start ticks 639305214834918403 physical read returned **20/20 stat selectors, 40/40 ordinary/unbuffed raw candidates**, mapped armor **4156**, Attack Power **281**, Strength **267**, Endurance **263** and 16 others, with owner self key 239816685251645959 and the correct patched executable SHA. Ignored source `artifacts/physical-native-stats-fafc11ddc286445e9f729186558ac58e.json`, SHA-256 `99BC1EBE24B887B413219CA6A1F22089DB6BB332A12410FABDD96859FBE7D42B`. Focused **14/14** C# tests, **63/63** adjacent .NET tests, **106/106** Python admission/composite tests passed; Debug and Release builds both zero warnings/errors. This validates bounded native retrieval and exact-build owner/type checks, **not** API equality for every field, buffs/adjustment semantics, numeric unit scale, changed-state freshness or restart durability. The combined player-state collector still refuses build-1179 `--include-stats` until its separate source-pinned integration is verified. No gameplay input/focus change.

**November 17, ~16:55 EST — physical 1179 two-capture comparison/history and raw-kind CLI visibility verified.** A second read-only composite of the same exact PID 77980, start ticks 639305214834918403, build SHA and self key saved ignored `artifacts/physical-state-377cf14c9ccf468c8186abda517f2618/summary.json`; it independently replayed as the later source. `replay_physical_player_state.py --after` and `--history` both passed on the two real saved build-1179 captures: positional delta **(0,0,0)**, planar chord **0**, HP delta **0**, all **4/4** HP samples present, HP min/max **18208/18208**, no native stats (correctly not comparable). These static observations qualify actual patched-build compare/history plumbing, not position/HP freshness under an induced change or travel causation. The collector's headless CLI now exposes the **raw optional** `resourceKindCandidate` and `resourceKindSamplesCandidate` on 1179 when already present in its hashed vitals source, leaving historical 1177 CLI fields untouched; raw kind **1** has no assigned Mana/Energy semantics. Focused old/new composite tests **58/58** passed, including a fix to isolate a mutable mock fixture before updating its synthetic build. No gameplay input or focus change.

**November 17, ~16:53 EST — dual-build combined player-state capture and offline replay restored on RIFT 1179.** Existing `scripts/collect_physical_player_state.py` and `scripts/replay_physical_player_state.py` now admit only the historical 1177 and exact postpatch 1179 executable SHA-256 and require every player-context, position and vitals source, process epoch, module, self key and HP burst summary to match the single pinned build and source file hashes. Historical 1177 receipts, their stats opt-in and offline replay remain valid; on 1179 the as-yet-unqualified stats source is explicitly refused before any output directory is created, and replay rejects forged stats or mixed 1177/1179 evidence. A fresh **no-input, read-only** three-reader capture on verified AMD-DESKTOP physical RIFT PID 77980/start ticks 639305214834918403/build SHA `DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01` saved ignored `artifacts/physical-state-823259777a354eec955929eec2611494/summary.json`: Atank self key 239816685251645959, level 45, calling warrior candidate, combat false candidate, selected fallback key 9223372039170078565, player XYZ (674.8662,850.6505,354.75247), HP **18208/18208**, Mana/Energy unavailable. Independent offline replay passed with exactly three SHA-pinned sources and summary digest `38CB29292D82C40362B7CA6BA818917AFB55350FA1F6B0BA4EDF8564D61B5AB6`; all **58/58** focused old/new composite tests passed. The result is a sequential, **NOT atomic** same-epoch candidate receipt; changed-state freshness, independently confirmed gameplay semantics, Mana/Energy, patched stat offsets, route readiness and restart durability remain unqualified. No gameplay input or focus change.

**November 17, ~16:45 EST — player level/calling/combat and fallback target context restored on build 1179 (read-only).** Offline exact-binary byte/xref comparison independently relocated level getter `0x9200C0→0x920580`, level selector `0x2F58270→0x2F69270`, combat getter `0x5F2FB0→0x5F3480`, and calling getter `0x5E36D0→0x5E3BA0`. Existing verified patched-build player-owner vtable/getter and health/presence/selection selectors replace the stale old-build owner descriptor; 1177 path remains unchanged. `sample-current-player-context` now accepts explicit current SHA through its bound read lease, exact-session identity and Python wrapper admission; unqualified SHA fails closed. On verified physical AMD-DESKTOP PID 77980/start ticks 639305214834918403/build SHA `DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01`, the bounded 2-sample no-input read returned same self key 239816685251645959, **level 45**, **calling 1 (`warrior` candidate)**, **combat byte 0 (`false` candidate)**, and fallback target key **9223372039170078565** in both samples, agreeing with the previously independent selected-position and loaded-unit readers (ignored source `artifacts/physical-native-player-context-25466f6c1b7149378bf5349967a080b7.json`, SHA `45E42239729F6962742452D14B2FE9BD9D07639C411BD3765FA4726F0390D28E`). **27/27** focused .NET and **6/6** Python regression tests passed; CLI build zero warnings/errors. This qualifies exact-build executable retrieval and cross-reader identity, **not** changed-level/combat/calling, gameplay-selected target semantics, source freshness under change or full-game restart durability. No gameplay input/focus change.

**November 17, ~16:39 EST — build-1179 HP reader now exposes optional bounded raw resource kind without promoting Mana/Energy.** The existing owner-checked native HP read optionally probes the historical `component+0x40 → resource owner+0x168` discriminator on the patched build with two stable pointer/value reads. An invalid/changed/unreasonable optional kind is withheld without discarding verified HP; Mana and Energy remain explicitly `postpatch-*-type-unqualified`. The physical no-input 2-sample capture on verified AMD-DESKTOP PID 77980/start ticks 639305214834918403/executable SHA `DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01` returned **raw resource kind 1 in both samples**, self key 239816685251645959, and **HP 18208/18208 twice** (ignored evidence `artifacts/physical-native-vitals-fcb03efd0ec6481989833717d4171967.json`, SHA `8F5D8A7266AD691AF064A4904F26BE60A6640EA12FA31AE4DE87445BE2A2963A`). `physical_rift.py` now surfaces `resourceKindCandidate` and all per-burst raw kinds on exact 1179 only, preserving historical SHA-pinned replay shape; raw replay returned `[1,1]`. **24/24** focused .NET and **60/60** adjacent Python tests passed. Kind-1 gameplay meaning, type source, HP changed-state freshness, Mana/Energy type addresses and resource amounts remain unqualified; no game input/focus change.

**November 17, ~16:29 EST — build-1179 selected-target XYZ independently cross-checked against bounded loaded-unit positions (read-only).** On verified AMD-DESKTOP, physical RIFT PID 77980/start ticks 639305214834918403/executable SHA `DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01`, a fresh 512-limit unit scan examined 301 units and yielded 35 position candidates (ignored source `artifacts/physical-native-unit-positions-20a243f6092f4245936789237ea74b23.json`). An independently triggered two-sample selected-target burst ~28.081 seconds later (ignored source `artifacts/physical-native-selected-position-d7f86b021318470eb03ed7a7d36a6a9a.json`) matched loaded-unit key **9223372039170078565** and exact XYZ **(667.1771850585938, 850.9259643554688, 364.6651611328125)**, with self key 239816685251645959 and identical process/build identity. New offline `scripts/compare_selected_unit_positions.py --selected <selected-report.json> --units <unit-report.json>` validates both native contracts, owner/build epoch, raw-bit/position guardrails, bounded time separation, and reports agreement/disagreement without claiming atomic samples, target-switch semantics or changed-state freshness. Real saved reports yielded `exact-position-agreement-candidate` and position difference `0.0`; **15/15** cross-reader/adjacent Python regression tests passed including synthetic mismatch, wrong owner/process, stale sample and incomplete coverage. The two readers still ultimately rely on RIFT memory and may share a cached position: this is **corroborating candidate evidence**, not proof of gameplay-selected identity, freshness on change, occlusion, world coverage, or restart survival. No gameplay input/focus change.

**November 17, ~16:19 EST — build-1179 selected-target position now supports bounded read-only bursts.** On machine-local verified **AMD-DESKTOP**, physical RIFT PID 77980/start ticks 639305214834918403/executable SHA `DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01`, the standalone `sample-current-selected-position` and `scripts/physical_rift.py --read-native selected-position --samples 3 --interval-ms 250` completed one lease/session with **3/3 owner-checked candidate samples** (ignored evidence `artifacts/physical-native-selected-position-8c867de74c804d5186ee2eef64e437f7.json`). All returned self key 239816685251645959, fallback target key 9223372039170078565 and XYZ (667.177185,850.925964,364.665161) with stable optical projection and in-viewport pixel candidate. This follows a distinct earlier `no-target` observation, but there was **no controlled target switch**, so changing selection, source freshness, target game meaning and restart durability remain unqualified. The new CLI retains each sampled value/timestamp, rejects mixed self/process identity, incomplete or forged row evidence, and keeps one-sample report compatibility. Focused .NET 6/6 and Python 5/5 passed; Release and Debug builds completed with no warnings. No game input or focus change. The older `facing --include-target` path remains intentionally blocked on 1179 pending its own source recovery; use the separate selected-position path instead.

**November 17, ~14:19 EST — build-1179 native HP candidate restored and read on physical RIFT.** Exact-SHA 1177/1179 executable disassembly found relocated HP selector `0x2F68850`, clock global `0x33EDA70`, HP record vtable `0x2C2B330`, descriptor getter `0x20C7AC0`, descriptor global `0x3572B30`, descriptor vtable `0x2C3A098`, and descriptor type getter `0x20F8D10`. The existing owner/type/cache/bracketed read and numeric HP calculation now select these values for 1179, preserving 1177, while **Mana/Energy remain explicitly unqualified and unavailable on 1179**. On verified AMD-DESKTOP physical RIFT PID 77980, Atank native HP returned `18208/18208` (raw report `artifacts/physical-native-vitals-190ba85e042b449f8c3a9879c6e5972a.json`). A passive three-sample burst over ~642ms returned the same player key and `18208/18208` in all samples, with consistent raw input/record guards and zero delta (report `artifacts/physical-native-vitals-841a9ef586c74404b3c59b08b46be563.json`). The offline burst summarizer now recognizes both exact SHA pins and refuses mixed identity; 31 focused .NET, 16 Python, and the full 1,428-test native .NET suite passed. This proves working exact-build read-only HP retrieval, **not independent changed-health correlation, source freshness under change or full-game restart durability**. No game input or focus change.

**November 17, ~14:08 EST — standalone build-1179 selected-target position candidate path restored, with no-target case observed.** SHA-pinned 1177/1179 executable disassembly relocated the native target getter `0x5ECCA0`→`0x5ED170`, health selector `0x2F57850`→`0x2F68850`, selection selector `0x2F57260`→`0x2F68260`, presence selector `0x2F582E0`→`0x2F692E0`, and player-owner vtable `0x2927448`→`0x2933218` (six matching virtual slots). A new read-only `sample-current-selected-position` CLI and `physical_rift.py --read-native selected-position` use the conditional fallback-key branch, exact player/entity/position owner checks, raw bits and bracketed optical projection; active selection overrides are withheld, and legacy vitals remain blocked. On verified physical AMD-DESKTOP PID 77980 build 1179 the first run returned **`no-target`** with raw fallback key zero, self key matching Atank and stable camera (ignored report `artifacts/physical-native-selected-position-2b799fdd40dd4d7ea5e3ec20a64b94e4.json`). This confirms an executable no-target path, **not positive selected-target XYZ or key-selection semantics**; changed-target test requires a separately supervised target selection. Focused .NET tests **17/17** and Python **12/12** passed. No gameplay input/focus change.

**November 17, ~14:00 EST — build 1179 loaded-unit positions restored and observed live (read-only).** The existing bounded `sample-current-unit-positions` scanner now selects the exact-build unit manager and position selector for 1177 or 1179, retaining position vtable/owner, payload, camera, process-epoch and SHA admission checks. On verified AMD-DESKTOP physical RIFT PID 77980/Atank, the full no-input sample traversed **454/454 unit-table buckets**, examined 311 entries, found 45 owner-checked position candidates (266 without position), and reported zero unreadable entities or bucket chains; camera projection remained stable, with three candidate projected points inside the viewport. Report: ignored `artifacts/physical-native-unit-positions-31df35767a874f5e8f82a8c99f5b4086.json`. A separate 128-unit scan returned 17 positions. Focused .NET tests **13/13** and Python tests **8/8** passed; native CLI built with zero warnings. These are loaded-unit positions, **not selected-target identification, verified line-of-sight, complete world coverage, semantic freshness, or route clearance**. No game input/focus change occurred. Next: recover selected-target key/XYZ without the old-build health dependency, then health/resources independently.

**November 17, ~13:51 EST — optical-camera candidate restored on build 1179.** A hash-pinned static comparison against the preserved 1177 executable identified current-build camera global RVA `0x3374008`, view-manager global `0x3383CB0`, selected provider vtable `0x271E930` and getter `0xF88550`, wrapper vtable `0x271ECB8`, and NiCamera vtable `0x275BC40`. The existing owner/dispatch/payload brackets now apply those offsets only to build 1179, retaining the historical path for replay. On verified AMD-DESKTOP physical PID 77980, the no-input two-sample facing capture returned optical camera `available-candidate` with bearing ~178.1297°, pitch ~−12.9177°, finite eye and projection, and an in-viewport projected player point (~0.50000, 0.58664). Source: ignored `artifacts/physical-native-facing-f6b5c0cfd1fe42278a9128b55dfa5b7d.json`; 47 focused .NET and 12 Python tests passed. Camera-only changed-state, image-to-world depth, selected-target projection and arbitrary-route acceptance remain unqualified. No game input or focus change was performed.

**November 17, ~13:46 EST — build 1179 raw orientation reader restored.** On verified AMD-DESKTOP, the standalone `sample-current-orientation` command now accepts the exact patched-game SHA while preserving the historical build and rejecting unqualified hashes. The physical, no-input two-sample read for PID 77980/Atank completed with matching owner and structurally valid primary/secondary matrices (local evidence `artifacts/physical-native-orientation-2fafd02e46ba4fa4afd371acdc7a30de.json`); 19 focused .NET tests and 4 Python admission tests passed. Orientation remains a raw matrix candidate, not qualified live heading/camera freshness. A separate facing observation confirmed the optical camera remains unavailable on build 1179. Waypoints preflight returned `ready` but the GUI is not assumed running; no route or game input was executed.

**November 17, ~13:30 EST — RIFT build 1179 recovery handoff saved.** On verified AMD-DESKTOP, RR2's restored exact-build position/facing/actor-pose readers and physical movement calibration remain the latest demonstrated core capabilities; .NET Release regression passed 1,864 tests. The new handoff also covers 79 postpatch admission tests, 65 passive reader tests, independent five-report correlation (with the unobserved gap explicitly *not* counted as travel), the shared Update Helper baseline, the latest recovery commits and unqualified native/camera/route-survival work. RIFT PID 77980 was visible at handoff, but the Waypoints GUI was **not** listed in the fresh desktop window inventory; rediscover rather than assuming it is open. No input was sent for this handoff. See [current RIFT 1179 handoff](handoff-2026-11-17-1330est-postpatch-rr2.md).

**November 16, 11:02 EST — P1 bounded screenshot-pixel ambiguity probe works offline; live WGC gate remains quarantined.**
`physical_pixel_surface.py --pixel-selection-radius 1..3` now retains the original center ray and samples the cardinal neighbors at each integer offset (at most 13 rays) against one pinned, parsed OBJ. The returned `pixelFootprint` reports first-hit mesh groups/depths, missing hits and `ambiguousFirstSurface`; a radius of zero preserves the historical single-ray result. The real November 13 WGC corner at pixel (1115,286) now explicitly reports mixed terrain/wall candidate first hits within two pixels, without snapping, claiming occlusion or admitting movement. Thirty-two focused surface/landmark tests and 96 P1/neighboring tests passed. An end-to-end replay of the real Nov 12 guard-foot WGC screenshot at pixel (962,321) with radius 2 returned nine of nine first-hit candidates in the same source terrain group (26.0102–26.2277 native units of ray depth), contrasting with the thin-wall ambiguity while still carrying no depth/occlusion authority. On independently verified AMD-DESKTOP, a fresh same-build physical RIFT session PID77704/start ticks 639304372516074064 provided native-facing data (Atank XYZ 7218.976,873.204,3026.447), but the exact-PID WGC attempt refused `desktop-turn-recovery-required`. A read-only check found the existing Workbridge desktop-input lock and one quarantine sidecar. Neither was changed; no game input or focus change occurred. Live visual depth, same-world noncoplanar obstacle registration and physical route clearance remain outstanding.

**November 16, 09:51 EST — P1 silhouette uncertainty reproduced; live PID changed safely.**
At the saved left-wall landmark, pixel (1115,286) misses the very thin wall
and intersects farther terrain. Pixel (1113,286), within the original ±3-pixel
manual-selection uncertainty, intersects the wall and reaches within 0.00736
native units of the corresponding source vertex. Do not automatically treat
a single center-pixel first hit as a visible floor or invent depth certainty;
real-archive regression added. Read-only physical facing against freshly
verified AMD-DESKTOP PID95472 succeeded at XYZ (7189.787,871.787,3036.365),
near the separately mapped rack. A later WGC/native observation correctly
refused `not-running`; RIFT had restarted to PID77704. No automatic process
rebind, focus change or gameplay input. A new stable exact-process WGC/Havok
world bracket is still needed before full P1 live registration can proceed.

**November 16, 09:43 EST — P1 three-corner screenshot/OBJ visual alignment replay passed.**
A second independently retained physical WGC frame (Nov 13, PID34468) has
three manually selected structural corners that are exact courtyard OBJ
vertices. The same-build native camera is raw-bit/projection-identical on both
sides of the 2.724684-second image bracket. The points reproject to within
1.5340/1.5550/2.9212 pixels (all inside ±3-pixel manual selection); their
pixel viewing rays miss source vertices by only 0.0401–0.0810 native units.
Deliberately translating source XYZ +10 X causes 323–427-pixel mismatch;
+10 Z causes 82–243 pixels; +1 Y causes 33–51 pixels. This is meaningful
**localized render-mesh X/Z alignment evidence**, unlike flat ground alone.
New read-only CLI `scripts/physical_pixel_landmarks.py` and ignored source-hashed
`artifacts/pixel-surface-p1-20261116/three-landmark-visual-registration.json`
preserve the witness. **93 combined focused tests passed.** Arbitrary pixel
visible depth, full source/instance registration, obstacle collision and
navigation clearance remain unqualified; no input was sent.
[Landmark CLI and limits](workflows/physical-world-screen.md#offline-screenshot-pixel-to-3d-mesh-candidate-surfaces-p1-november-16).

**November 16, 09:30 EST — P1 independent source/native anchor audit works offline on AMD-DESKTOP.**
Optional SHA-pinned RiftWorld armor-rack reports are now cross-checked against
the same retained WGC pixel/mesh hit for process epoch, executable build,
module mapping and source/native rack pose. The genuine native/source rack
pose agrees to 0.00001348 translation and 8.13e-8 basis units, but the
historical WGC frame is PID51524 (Nov 12) and the rack is PID37928 (Nov 16).
The command therefore correctly reports a **blocked cross-epoch join**, not
registered screenshot geometry; no independent screenshot Havok-world ID,
visual depth, full mesh frame or clearance proof exists. The old pixel still
hits its candidate terrain triangle 13693. All 84 focused tests pass,
including archived cross-project negative acceptance, no game reads/input.
[Source-anchor audit](workflows/physical-world-screen.md#offline-screenshot-pixel-to-3d-mesh-candidate-surfaces-p1-november-16).

**November 16 — P1 screenshot pixel-to-real-mesh candidate hits work offline on AMD-DESKTOP.**
New `scripts/physical_pixel_surface.py` intersects the retained, source-hashed
native WGC camera ray with explicitly SHA-pinned triangular RiftWorld OBJ
geometry under a declared source/native transform *hypothesis*. Two genuine
Nov 12 screenshots replayed against 227,051 courtyard triangles: guard-foot
pixel (962,321) hit a terrain mesh 0.03460 native units from saved target XYZ;
player pixel (641,446) hit terrain 0.07944 units from saved player XYZ. Both
also intersected deeper water meshes. The source-frame identity hypothesis,
mesh hash, exact hits and replay jobs are retained in
`artifacts/pixel-surface-p1-20261116/replay.json` (ignored local evidence).
All eight saved-route ground pixels hit terrain first (0.0346–0.0924
native-unit residuals). Exact triangle selection separates terrain from
deeper water and rejects nonintersected choices; repeated queries reuse one
parsed mesh. A crucial negative control showed **+10 X mesh displacement
preserves every residual**, whereas +1 Y increases errors to 1.30–2.19:
**flat-ground pixels corroborate terrain height, not X/Z world registration**.
77 focused tests (including optional real-archive/negative controls) passed.
Current source/native world registration, visibility, collision, correct
floor and traversal remain unqualified; movement/input stayed disabled.
[P1 workflow and limits](workflows/physical-world-screen.md#offline-screenshot-pixel-to-3d-mesh-candidate-surfaces-p1-november-16).

**November 16 — physical screenshot-pixel to 3D viewing ray works offline on AMD-DESKTOP.**
New `physical_pixel_ray.py` reuses matched WGC/native brackets, camera float32
projection and verified client offsets to return a source-hashed, no-depth
unit viewing ray without NumPy. Two preserved Nov 12 physical captures replayed:
(962,321) missed its recorded target XYZ by 0.0280 native units; (641,446)
missed its recorded player XYZ by 0.0200. 57 focused/adjacent Python tests pass;
no RIFT process was accessed and no movement was sent. Next: intersect only
registered, qualified terrain/obstacle geometry with multiple-hit/occlusion
uncertainty; never equate a viewing ray with a navigable world-surface pick.
[Implementation and limits](workflows/physical-world-screen.md#offline-screenshot-pixel-to-3d-viewing-ray-november-16-2026).

**November 14 — batched navigation control pauses verified offline on AMD-DESKTOP.**
Normal and survival route playback now use one native process per explicit-stop
interval, retaining automatic corner pauses inside that process. Versioned pause
receipts require released input and a stationary pose pair before advancing the
durable checkpoint. STOP, ownership, position/height/bearing, survival baseline
and the shared deadline are checked before another span starts. Truncated native
paths are reported explicitly and rejected as survival/export corridor evidence.
The combined focused Python suite passed 139 tests; the native follower suite
passed 74 tests. These changes have not yet received physical acceptance or a
measured timing comparison. Earlier separate 24-point forward STOP/Resume and
full reverse tests passed using the preceding reader-fixed build; reverse final
error was 0.158 units with released input and zero settled drift. Visual camera
smoothness and hostile recovery/rejoin remain unverified. Next: verify batched
travel timing in an authorized bounded run and restore fresh survival telemetry.

**November 14 — hunt safety retreat wired and tested offline; live Resume pending.**
After verified encounter cleanup, low health/losing conditions or the local
two-minute hunt timeout now use the same run's retained outbound corridor toward
the safe anchor. The existing survival controller assesses current telemetry
before movement, retreats, recovers and finishes at safety without rejoining
the hostile point. A fresh stationary pose after recovery must still match the
anchor. This path reports `retreated-no-qualified-kill`; arbitrary blocked
outcomes, identity/selection changes, unknown release, STOP and the global trip
deadline cannot authorize return movement. The root's combined Python gate
passed 81 mission/runtime/policy/route-runner tests, and the combined native
movement/input gate passed 156 tests. Physical round-trip and hostile
retreat/recovery acceptance remain pending. The one-shot target-cycle CLI is
implemented and tested separately; the mission does not yet use it, and its
live Tab response remains unverified. [Mission operations](reference/hunt-mission.md).

**November 14 — Casting 0.5.1 activated; camp approach stopped safely before the hunt.**
On AMD-DESKTOP, the backed-up local installation loaded 0.5.1 and published two
advancing nonce/player-bound survival frames, including `deathScope=exact-unit-death/1`.
The exact Death event retains optional kill credit after selection clears; its
combat acceptance remains pending. Two continuous approach legs arrived with
verified release. A subsequent 12.79-unit leg missed the 0.30-unit arrival radius
and halted on the unchanged drift guard, 0.635 units from its goal. Its native
receipt reports successful release and no pressed inputs; two later poses were
identical. No deliberate encounter was started, and movement remains stopped
pending explicit Resume and physical acceptance. The cached RiftWorld detour is preview
context; only actual native walked receipts can become the retreat corridor.
The trace attributes the miss to a 1.61-degree initial residual accepted by the
old two-degree departure limit. A distance-aware initial alignment limit now
reduces this leg's tolerance to 1.209 degrees before W starts, without changing
moving steering, the drift guard or the arrival radius. The trace-shaped
regression and 135 neighboring Release tests pass; the active Debug helper is
rebuilt. This correction still needs physical acceptance after explicit Resume.
The failed leg nevertheless used one W hold and no moving A/D events; 34
forward-motion samples had a 0.005574-degree optical camera yaw candidate range.
That is retained candidate evidence, not visual or universal camera acceptance.
Evidence: `artifacts/hunt-loop-20261114/live-051-report.json`,
`artifacts/waypoint-run-e701dbbbf36b4e168809545dd5d5c97d.json`, its input receipt,
and `artifacts/hunt-loop-20261114/approach-halt-camera.json`.

**November 14 — bounded hunt mission CLI implemented offline; physical acceptance pending.**
The new CLI validates a hash-bound safe anchor, outbound route, survival profile,
exact selected target and bounded hunt area; runs the survival-aware outbound
route; and returns over the verified native path actually walked. It credits
only a fresh exact-player kill proof. A safe round trip without that proof is
reported as `returned-no-qualified-kill`, not a completed hunt. STOP and the
overall trip deadline share one latch across every stage, and an ambiguous
encounter checkpoint cannot be resumed automatically. General nearby-target
selection is not implemented. Focused and neighboring offline tests pass; no
physical safe-to-hunt-to-safe acceptance has occurred.
[Operational reference](reference/hunt-mission.md) ·
[Survival evidence and limits](reference/waypoint-survival-2026-11-14.md).

**November 14 — incoming damage measured in a physical Coastal Stalker encounter.**
On AMD-DESKTOP, run 09 captured Maul from the selected hostile to the exact
player. Native HP reached 18,049 then returned to 18,208/18,208, while separately
timed addon samples reached 18,014. Target loss halted the run before automatic
route continuation. A separate explicit Resume finished all three waypoints.
After addon reload and setup, the left-side ability toolbar and Cancel/STOP
were visibly clear of the minimap at 1266×714.
[Hostile telemetry](../artifacts/survival-hostile-20261114/telemetry09.jsonl) ·
[Run result](../artifacts/survival-hostile-20261114/run09.jsonl) ·
[Resume receipt](../artifacts/survival-waypoint-run-d14c38a5a8ed47aca94b5a4a2129a7d2.json).

**November 14 — survival route automatically retreated and finished on AMD-DESKTOP.**
Trial 05 handled one native combat interruption, retreated, then retraced the
walked corridor to the interruption point before continuing to its pending
waypoint. Retreat and return together covered 18.987737 auxiliary units. The
helper reached all three waypoints in 39.037 seconds with final error 0.208768
units, verified release and no pressed inputs. The level 50 Elite Practice Dummy
did not retaliate. The damage-only level 45 Warrior profile's next case is an
appropriately leveled hostile with measured incoming damage and recovery.
After trial 05, the native sample showed full HP and raw combat byte 0.
The compact Waypoints GUI displayed all controls and was idle on the original
six-point route with the damage profile configured, survival enabled and
preflight ready.
[Trial 05 receipt](../artifacts/survival-waypoint-run-8ba1a1565aad434aaa91b55d3da65621.json) ·
[Survival results and CLI](reference/waypoint-survival-2026-11-14.md).

**Earlier November 14 — long-route camera acceptance and survival foundations.**
This entry records the starting point for the live survival milestone above. On
AMD-DESKTOP, the sparse-steering controller completed a 72.802-unit configured
courtyard loop with eight legs/corners and returned within 0.254 units of its
starting area. Every leg used one forward hold with zero moving A/D corrections.
Same-read optical camera candidates showed zero significant straight-leg yaw
reversals; maximum yaw range was 0.02524 degrees. The recording and inspected
straight-leg frames show steady follow without the previous alternating shake.
This qualifies this clear courtyard case, not arbitrary routes or universal
camera behavior. A first attempt halted safely on native-read lease contention;
the complete rerun retained release/stationarity and all eight arrivals.
Evidence: `artifacts/movement-upgrade/long-camera-route-final/receipt.json`,
`camera-analysis.json`, `route-camera.mp4`, `straight-leg-contact-sheet.png`.

Combat/survival implementation has started: `survival_state.py` re-verifies
composite sources and reports per-field observations/readiness gaps;
`player_action_coordinator.py` implements tested logical movement/combat/recovery
handoffs with latched STOP and uncertain-release handling. It is not yet wired
as a live combat runtime. A fresh physical composite reports HP candidate
18208/18208, level 45 and combat byte zero. A new strict ReaderBridge 0.3.2
decoder recovered checksum-valid API-published HP 18208/18208 and Power 100 from
two advancing same-process packets. The reusable bounded acquisition CLI then
captured generations 14244 and 14246, each matched to its same-generation
coordinate companion and exact native player ID. Power maximum may be the
producer's default; field-specific freshness and changed-state meaning remain
unqualified. The successful retained pair is under
`artifacts/survival-readerbridge-20261114/verified-pair/`.
Learned abilities, current action bindings/readiness and defensive actions remain
the next implementation dependencies. No attack, cast, heal or retreat was run.
Evidence: `artifacts/survival-initial-20261114/assessment.json` and
`artifacts/survival-readerbridge-20261114/`.

**November 14 — reduced left/right movement corrections:** The user reported
camera shaking with Smart Camera both on and off. Retained traces showed repeated
A/D turns while forward input remained held. Continuous travel now ignores small
heading changes, reserves brief nudges for meaningful corridor departure, spaces
corrections by time/progress and suppresses steering in the final 1.5 units.
Initial turns release early for observed coast and must settle within 2 degrees
before W. The first sparse return trial safely hit the unchanged drift guard;
that exposed the initial-alignment coast issue and led to the settlement fix.
The corrected live out/back legs covered 4.890 and 4.807 units and arrived with
0.227/0.194-unit error, **zero A/D corrections after W began**, and verified
release/no held inputs. STOP and the original route/selection were retained.
119 focused native/legacy tests pass; Debug and Release builds pass. Evidence:
`artifacts/movement-upgrade/sparse-steering-live-final.json`. These traces verify
reduced steering; camera appearance across other routes remains a user check.

## November 14, 2026 — Waypoints v1.2.0 movement helper

On AMD-DESKTOP, the CLI can now select a destination on the Waypoints map or
follow a saved route by holding W and steering with A/D from native pose reads.
`move pick` previews the map destination before execution. Route playback visits
the recorded waypoints and advances its checkpoint only after a settled arrival.
The pulse engine remains selectable, and `Waypoints-Legacy.cmd` launches the
preserved `a4711ed` helper.

On physical RIFT, a 3-unit forward move finished 0.112274 units from its goal.
It used two W holds separated by a 309 ms correction gap. A separate trial
requested STOP 120 ms after observing W held. The native receipt reported
release, Windows showed no monitored inputs down, two post-STOP poses showed
zero drift, and the route retained cursor 1. Evidence is in
`artifacts/movement-upgrade/short-forward.json` and `long-route-stopped.json`.

The first Resume reached cursor 2 and halted when the character did not settle
at point 3. After adjustments to steering and braking, Resume completed the
seven remaining legs and saved cursor 9 of 9. The route totalled 23.10184
planned units across eight traversals of the same clear 2.89-unit segment,
with turns between legs. Final error was 0.240193 units. The stationary check
passed, the helper reported release, and Windows showed no monitored input down.
See `artifacts/movement-upgrade/long-route-resumed.json`.

A separate single-leg trial targeted a point 10.000 units ahead and then the
original position, 9.757 units from the settled outbound point. Each leg used
one W hold. Final errors were 0.243274 and 0.252260 units respectively. Both
receipts confirmed release and no monitored inputs down. Two final poses had
zero position and bearing drift. See `artifacts/movement-upgrade/10-unit-out-and-back.json`.

The Waypoints CLI projected a pixel on its 411 × 182 map and executed `move pick`.
The character settled 0.203314 units from the projected destination, and the
saved route was unchanged. The preserved v1.1.0 helper also started without
game input and closed its own session with its workers released. See
`artifacts/movement-upgrade/map-click-move.json` and `legacy-smoke.json`.

With **Click to move** enabled in the GUI, the first pointer click was refused
before input because the rendered map origin was stale. A later click on the
refreshed map reached its destination with 0.264446 units of error. The loaded
six-point route remained clean at revision 1 with point 6 selected. See
`artifacts/waypoint-run-18ceec53f31d4b948e6c2fdadf11d197.json` and
`artifacts/movement-upgrade/gui-click-status.json`.

The final `move.to` returned the character within 0.166 units of the original
position. Waypoints v1.2.0 was visible and idle in continuous mode with STOP
latched, no release fault and click-to-move off. The original six-point route
was clean at revision 1 with point 6 selected. Map range was 10, live pose was
on and overlays were off. See `artifacts/movement-upgrade/final-state.json`.

All 202 focused Python tests and 114 focused native tests passed. The native
Release build completed with zero warnings and errors. Optional Qt checks
were unavailable because PySide6 was absent.

The native helper pins the process, window and player, checks the travel corridor
and releases its held keys on a halt. These trials covered clear ground.
Num Lock autorun cancellation remains unqualified.
[CLI usage](workflows/physical-waypoints.md) · [Upgrade and acceptance plan](planning/movement-helper-upgrade-2026-11-14.md)

AI-scaffolding clarification November 14: local autonomy remains the target,
but ChatGPT/AI may temporarily control the player for missing/blocked/insufficient
local behavior and may be preferred when overall benefits justify it. Maintain
one action owner, explicit handoffs and existing STOP/identity/freshness/release
checks. The [runtime requirements](planning/implementation-roadmap.md#autonomous-runtime-and-compute-requirements)
now reflect this exception. No gameplay run was started.

Product clarification November 14: the target is a **local automated player**,
making its own gameplay decisions without AI/human control per action. Local
policies own movement/combat/build/progression decisions to reduce compute and
model tokens. Ordinary in-run recovery/continuation can be automatic; operator
STOP/safety latches still require explicit Resume/new run. The
[runtime requirements](planning/implementation-roadmap.md#autonomous-runtime-and-compute-requirements)
and brief/guidance now distinguish this goal from existing manual/supervised
tools. This is recorded product direction, not an implemented runtime or live run.

Planning clarification November 14: **per-level skill/build choices and
conditional combat ability priorities** are required parts of progression.
The [roadmap](planning/implementation-roadmap.md#skill-progression-and-combat-decision-requirements)
now covers learned versus planned abilities, prerequisite order, damage/resource
trade-offs, cooldown/GCD/cast/channel timing, defensive decisions, level-up
reconciliation and whole-cycle XP/survival/recovery metrics. These systems are
not implemented by the existing casting diagnostics. No skills were allocated
and no game actions were performed in this planning update.

Planning clarification November 14: route travel also includes **threat
assessment and level-appropriate XP/level progression**. Avoid high-risk
hostiles, select suitable encounters, recover and preserve route progress;
use a safer known route or suitable leveling area when a destination is too
dangerous. XP/level readers are candidates, not a working leveling system.
The [ranked roadmap](planning/implementation-roadmap.md) now includes this
scope. No game input, combat or leveling run was started.

Planning correction November 14: **combat and survival are required for useful
route travel**. The [ranked roadmap](planning/implementation-roadmap.md) now puts
combat essentials, a minimal defensive encounter and travel/combat/recovery/Resume
integration ahead of longer-route expansion. Existing casting diagnostics are
not a combat controller. This is a planning update only; no new game actions.

Planning: the [current ranked RR2 roadmap](planning/implementation-roadmap.md)
and [Waypoints roadmap](planning/five-hour-recorded-routes-2026-11-12.md) were
reconciled November 13 with the longer-route release and physical-reader record.
Their ranked follow-ups replace older lab/foundation dispatch priorities.

**NOVEMBER 13 — LONGER WAYPOINT ROUTES IMPLEMENTED (OFFLINE VERIFIED):**
On verified AMD-DESKTOP, recording, saved routes, Forward/Reverse playback,
explicit Resume and Explore trail export now share 1,000-world-unit / 500-point
limits, with up to 30,000 recording samples. Whole-trip limits are 30 minutes,
8,192 pulses and 600 seconds requested key hold; the existing short-pulse,
per-segment progress/drift, freshness, identity, ownership and release checks
remain. CLI movement deadlines cover a full trip while STOP retains its short
deadline. Existing route/checkpoint formats and hashes remain compatible.
Preview Fit reaches 1,500 units. All route nodes/connectors remain visible and
selectable; number badges and world-beacon frames are bounded to 64 annotations
to keep large routes responsive. CLI transport admits large measured documents
under a bounded 2 MiB envelope. Focused checks passed **386 tests** after updating
old-limit GUI expectations, including a simulated 1,000-unit / 500-point trip,
90-unit face-then-walk Forward/Reverse, STOP/Resume within a long leg and beyond
20 units, blocked/stale-pose stops, shared budget exhaustion, legacy checkpoints
and large measured-route transport. Python compilation and Git whitespace checks
passed. Qt-specific compact-radar checks could not collect without PySide6;
no live game reads, movement, desktop control or helper restart occurred.
The larger route envelope is implemented, not live-qualified. Clear paths are
still required; terrain/obstacle planning is unchanged. See
[longer-route usage](workflows/physical-waypoints.md#longer-routes).

**NOVEMBER 13 — PLAYBACK FORWARD / REVERSE / RESUME HARDENING:**
On verified AMD-DESKTOP, all three actions now keep endpoint/readiness details
inside PLAYBACK, highlight ready actions, expose saved Resume direction and
original waypoint numbering, and retain full completed progress. Readiness and
execution share recording/measurement identity validation; malformed/incomplete
or foreign saved evidence cannot appear ready. A verified STOP sample now retains
its acquisition time/owner freshness, fixing unnecessarily disabled Resume.
Missing/invalid/completed or conflicting-direction Resume is refused before
starting work and does not change the selected checkpoint. CLI output separates
validated saved progress from active cursor state. Freshness transitions update
button state without new native reads. Focused checks passed **169 tests and 188
subtests** across core/CLI/Tk runs; the final endpoint-distance helper check passed.
Native normal/compact captures exposed clipped progress from verbose endpoint
reasons; tighter rows and concise distance text fixed it. Completed reverse
captures at 1120×850 and 980×740 show the full bar and disabled Resume.
Live CLI Play Forward completed a 2.5-unit clear-ground leg with a half-turn;
Play Reverse stopped after its first W pulse with cursor 1/2 and zero post-STOP
drift. Resume was immediately ready without Refresh, used the saved reverse
direction, and completed 2/2. All 20 turn/walk pulses released. Return error was
0.0454524 units and 0.172503°; completed Resume was refused without input. A
verification-script shell mismatch interrupted capture after Forward; movement
was stopped, capture corrected, and remaining checks completed without replaying
Forward. Original route, selection 7, range 10, cache/progress files and binding,
basis/library/style hashes, scene, radar/guide/trail settings and window bounds
were preserved/restored. Helper PID62724/session 3b341ae2e6844cf1a4a198f749bd24e5
is on Replay, Live pose on, overlays off, idle/STOP clear, physical RIFT PID34468.
Evidence: `artifacts/replay-playback-verification-20261113/final-verification.json`,
`stopped-state.json`, `completion.json`, native completed layout captures
`artifacts/replay-playback-completed-{normal,compact}-20261113.png` and
`artifacts/replay-playback-after-20261113.json`. The 20-unit open-ground limit remains.

**NOVEMBER 13 — LIVE CLI PLAYBACK / STOP / RESUME VERIFIED:**
On verified AMD-DESKTOP, physical RIFT PID34468, a reviewed clear-ground three-unit
manual route passed via CLI. STOP after the first 150 ms W pulse retained cursor
1/2; native post-STOP samples had 0 XYZ and yaw drift. Resume completed cursor
2/2 with two further 150 ms W pulses, all three native release receipts passing.
Final endpoint error was 0.127844 units (arrival radius 0.30); net trial movement
was 2.872161 units, with no turn input. Before/STOP/completed screenshots were
reviewed. An earlier preflight detected a position/facing change and blocked before input.
No application fix was needed. Original route, selection 7, range 10, route cache,
checkpoint path/content, progress archives, basis/library/style hashes, scene,
radar/guide settings and empty trail were restored/preserved. Helper was reopened
to reset the temporary checkpoint override; PID77524/session
1c1effd6a55e48bca064d21adfcdcd21 remains on Replay, Live pose on, overlays off,
idle and STOP clear. Atank remains at the trial endpoint.
Evidence: `artifacts/short-playback-stop-resume-20261113/final-verification.json`,
`stop-result.json`, `resume-result.json`, and the three observation receipts
`artifacts/short-playback-{before-refresh,after-stop,after-resume}-20261113.json`.

**NOVEMBER 13 — FINAL CROSS-TAB USABILITY PASS:**
On verified AMD-DESKTOP, unapplied edits now show a persistent clickable notice
and Edit tab star, with immediate Replay/direct movement/record/add/preview
readiness updates. Add X/Z refuses an existing draft consistently with CLI.
New point and `route select --clear [--discard-draft]` clear form selection
without editing the route. Repeated named current-position additions no longer
create a synthetic draft; explicit target labels retain their native provenance.
Scene/CLI capture readiness shares connection/busy/draft refusal reasons while
retaining separate measured-height counts and evidence readiness. General status
includes active tab/draft; CLI Scene output exposes capture errors and actual
nearby-file availability. Focused checks covered **150 tests and 162 subtests**
across runs. A stale recent-route fixture selected the wrong combobox/full path;
it now selects the actual readable recent entry and retains the Cancel guard.
Its final follow-up and new target-label check passed, with no unresolved failures.
Live CLI exercised all six tabs, selection clear, two named measured captures,
manual addition, capture ready/blocked transitions, rename, reorder and Undo on
a temporary unsaved route. Original route/basis/library/style hashes, recent
paths, selected point 7, preview range 10, scene references and empty trail were
preserved/restored; no game input or new input receipts. All twelve native
normal (1120×850) and compact (980×740) tab captures were inspected; controls,
hints and footer fit. Helper PID48540/session 2598e37b1c334ddeaae58777b5af27cc
remains on Replay, Live pose on, overlays off, physical RIFT PID34468.
Evidence: `artifacts/usability-live-verification-20261113.json`,
`artifacts/usability-{normal,compact}-{replay,edit,scene,explore,library,activity}-20261113.png`.

**NOVEMBER 13 — HEADER, LIVE POSE AND STOP:**
On verified AMD-DESKTOP, the header now has readable rounded XYZ/facing plus a
Fresh/Cached/Unavailable badge with acquisition age, paused refresh and pending
read state. Native movement events retain acquisition times; expired beacon
feedback retains historical timestamps without current coordinates. Hover shows
source/provenance, and Details opens full Activity. STOP has an actual F8
active/unavailable/inactive hint; idle STOP explicitly leaves game motion
unverified. CLI `pose status`, `pose refresh` and `pose set --live on/off` match
the header. `status.controls`, STOP output and diagnostics distinguish the latch,
owned work, pulse receipt references and stationary evidence. Idle STOP no
longer attaches a previous action receipt. CLI completion immediately restores
control readiness instead of waiting for the next live refresh.
The affected run passed **196 tests and 155 subtests**, zero failures/skips;
the final readiness adjustment and its new mailbox regression passed a further
**8 focused checks and 16 subtests**. Fake bounded-action tests cover unavailable
F8, pending STOP, delayed stationary evidence and idle evidence reset. Live
refresh/pause/idle STOP passed without game input. Native 1120×850 and 980×740
captures exposed extra status-strip height; compact Details padding restored
all seven normal-size rows and two full compact rows with the selection visible.
Original route/basis/library/style hashes, recent paths, scene references, empty
trail, preview range and selected point 7 were preserved/restored; overlays stay
off, Live pose on, STOP clear, and no new input receipts were produced. Helper
PID34424/session 5ea29deae29c4280967deed8b7f9ae80 remains on Replay, physical RIFT
PID34468. Real movement/F8 registration was not exercised in this change.
Evidence: `artifacts/header-live-verification-20261113.json` and native
`artifacts/header-verified-{normal,compact}-20261113.png`.
See [Header, live pose and STOP](workflows/physical-waypoints.md#header-live-pose-and-stop).

**NOVEMBER 13 — MAIN ROUTE LIST AND LOCAL PREVIEW:**
On verified AMD-DESKTOP, the main list now shows route numbers that match preview
badges, including reverse playback. Clicking an existing node or badge selects
its row without adding a duplicate or reading another pose; blank-space addition
retains the existing fresh-pose check and uses a new point name. Pending edit
fields block selection/addition until applied/reset. Row and marker hover details
include full names, cached distance and height context. Double-click/F2 opens
Edit without discarding drafts; empty/draft save readiness is explicit.
Denser rows and spacing fit all seven current points at normal size and keep two
full rows, including the selection, visible at 980×740. Preview counts expose
off-screen points. CLI `preview status`, `preview set --range` and `preview fit`
share the GUI display state, cached-pose age, named off-screen points and 20-unit
Fit limit; status/route-list/diagnostic snapshots include preview data. These
commands obtain no new pose and send no game input.
Focused checks passed **142 tests and 135 subtests**, zero failures/skips. Real-Tk
checks cover selection/addition, drafts, numbering, reverse drawing and Fit;
live CLI range/selection/Fit and a temporary 50-unit cap trial passed. RIFT
restarted during verification; readiness recovered the same build/player and
reused the movement basis for PID34468. Helper PID22380/session
b727215b402a4b76a16888eceaa0f6e0 remains on Replay with the original seven-point
route, selection 7 and preview range 10. Route/basis/library hashes, recent-route
history, trail, scene references, overlay settings and absent checkpoint were
preserved/restored. No game input was sent. The preview remains a cached local
reference with no terrain or clearance authority.
Evidence: `artifacts/route-preview-final-restored-20261113.json`,
`artifacts/route-preview-live-verification-20261113.json` and native
`artifacts/route-preview-final-{normal,compact}-20261113.png`.
See [Route list and local preview](workflows/physical-waypoints.md#route-list-and-local-preview).

**NOVEMBER 13 — ACTIVITY EVENT VIEW, FOLLOW/PAUSE AND DIAGNOSTICS CLI:**
On verified AMD-DESKTOP, Activity now reads the diagnostic event source instead
of unbounded hand-appended text. Local timestamps, severity colors, shared
severity/search filters, readable exception messages, optional multiline details,
follow/pause and view-only Clear/Show history work in the compact tab. The session
buffer retains 500 attempts; GUI output is limited to 100 events/64 KiB. Failed
writes remain visibly memory-only and copied reports retain their errors.
`diagnostics events` provides the same bounded data live or from saved logs with
no helper. Repeated queries do not log themselves; expected CLI refusals produce
one warning, with command/request correlation. Initial layout was found to pause
Follow and hide later receipts; explicit-interaction-only pausing fixes that.
Large errors also survive a disk-tail read starting mid-record. Normal/compact
native captures fit and resizing retained Follow. Final affected checks passed
**106 tests and 126 subtests**, zero failures/skips, including receipt publication,
Tk callbacks, worker failures, view clearing without disk changes and startup
recovery. Live invalid-route/error/refusal events, offline startup traceback,
actual clipboard copy and Explorer folder opening passed without game input.
Original route/basis/library hashes, XYZ/bearing, empty trail, overlay settings,
scene refs and absent checkpoint were preserved. Helper PID55596/session
792c117ba6ec46a3ab740acf1fc6e311 remains on Activity, physical RIFT PID40452.
Evidence: `artifacts/activity-live-final-verification-20261113.json`,
`artifacts/activity-live-verified-events-20261113.json` and native
`artifacts/activity-{new-normal,final-compact}-20261113.png`.
See [Activity operation](workflows/physical-waypoints.md#activity-and-diagnostics).

**NOVEMBER 13 — LIBRARY DISCOVERY, DETAILS AND ACTION POLISH:**
On verified AMD-DESKTOP, Library now shares case-insensitive name/ID/zone/error
search with CLI, filters cached metadata, sorts by readable name, shows result
counts/no matches and retains useful selection. Adjacent details expose ID/path,
distance, modification time, height counts and candidate context. Save/Load
readiness covers names, empty routes, drafts, busy work and malformed entries;
GUI Cancel and CLI unsaved refusals preserve the current document. Save/import
select the new copy; overwrite stays explicit CLI-only. `library select ID`
inspects without loading; list/show/status include row metadata and GUI readiness.
IDs resolve case-insensitively. Review caught and fixed valid numeric-string
coordinates being mislabeled by the new distance summary. Native normal/compact
captures exposed an overcrowded list; details moved alongside compact rows.
Focused checks passed **91 tests and 117 subtests**, zero failures/skips. Live
disposable save/import/load, duplicate refusal, explicit overwrite, search,
selection-only behavior, unsaved save/load handling and malformed load refusal
passed without game input. Original route/basis and existing library file hashes,
XYZ/bearing, scene refs, overlay settings and absent checkpoint were preserved.
Four disposable entries were archived outside the working library and their
recent-route link removed. Helper PID69332/sessionc6f22df289464417959e7422dd35a0b0
remains on Library, original route selected, bound to physical RIFT PID40452.
Evidence: `artifacts/library-live-check-20261113/` and native
`artifacts/library-{invalid,valid}-compact-20261113.png`.
See [Library operation](workflows/physical-waypoints.md#route-library-and-zone-context).

**NOVEMBER 13 — EXPLORE POLISH, RADAR RECOVERY AND CLI ALIGNMENT:**
On verified AMD-DESKTOP, Explore now explains guide readiness, exposes the shared
session arrival radius, shows progress/direction, and prevents accidental active
guide resets. Radar Recenter works after a drag; settled placement survives
reopening while startup stays hidden/locked. Captions distinguish actual radar
visibility from the requested setting. Trail segments show actual export readiness,
retain selection when new segments arrive, and warn before Clear/close discards
history. CLI matches these actions and summaries, validates radar settings before
mutation, and reports persistence failure. No-pose guide/trail starts expire after
four seconds; unapplied radar visibility returns configured/displayPending rather
than indefinite waiting. Normal/compact native captures exposed and corrected
caption/button clipping and a CLI-start direction display mismatch.
The final focused run passed **117 tests and 117 subtests**, zero failures/skips.
Live radar move/reset, placement across helper reopen, reverse guide radius and
duplicate-start refusal, fresh-sample passive arrival, stationary export refusal,
retained-trail close refusal and foreground-hidden deadlines passed without game
input. Original route/basis hashes and the live trial's XYZ/bearing were preserved;
test trail cleared, overlays stopped, radar 10u/85% and scene refs restored,
checkpoint still absent. Helper PID40316/sessionb485e196a24e4ef8beadcbce558f95db
remains on Explore, bound to physical RIFT PID40452. Evidence:
`artifacts/explore-polish-live-verification-20261113.json`,
`artifacts/explore-final-{normal,compact}-20261113.png`.
See [Explore operation](workflows/physical-waypoints.md#explore-while-playing).

**NOVEMBER 13 — PERSISTENT WAYPOINT ERROR LOGGING AND DIAGNOSTICS:**
On verified AMD-DESKTOP, Waypoints now saves rotating JSON-line logs with app,
session, thread and target context; Python failures retain bounded tracebacks and
CLI errors retain request IDs. Activity adds Open logs, Copy diagnostics and
logging health. The matching `diagnostics status/show/copy/open` CLI commands use
the running helper or explicitly labeled saved logs when no helper is running.
Startup, handled operation, unexpected Tk callback and worker errors are covered;
storage failure is fail-soft. The focused run passed **105 tests and 116 subtests**,
zero failures/skips/warnings. Live invalid-route and pre-window startup failures
were logged; real clipboard and Explorer actions worked. Normal/compact native
Activity captures fit. Original route/basis hashes, cached XYZ/bearing, disabled
overlays, scene references and absent checkpoint were preserved; no game input.
Helper PID34644/session43f3cadd5fb549a2b5ce90a28d93409c remains open on Activity,
bound to physical RIFT PID40452. Local evidence:
`artifacts/diagnostics-live-verification-20261113.json` and
`artifacts/diagnostics-activity-{normal,compact}-20261113.png`.
See [Activity and diagnostics](workflows/physical-waypoints.md#activity-and-diagnostics).

**NOVEMBER 13 — SCENE & BEACONS POLISH AND CLI PARITY:**
On verified AMD-DESKTOP/PID40452, the Scene tab shows fresh overlay visibility
separately from reader state, selection-aware marker guidance, controlled target
option restarts, and clearer capture/asset readiness. Open saved… / CLI `view load`
restore scene asset references without launching viewers; `beacons reset` matches
GUI appearance reset. Capture options are explicit in CLI, with a 120-second
deadline. Mixed estimated-height routes remain valid for beacons; strict image/3D
capture now explains its all-points-measured requirement before attempting work.
Live target changes retained radar/style; active manual guidance refused a change.
The magenta target and guided waypoint were visually checked over RIFT. A two-point
measured copy produced image/3D capture with no input or focus change. Original
route/basis/pose/settings/checkpoint were preserved; normal/compact app captures fit.
The affected run passed **125 tests and 117 subtests**, zero failures/skips/warnings.
An orphaned diagnostic test caused the reported recording-identity dialog; it was
closed, its invalid fixture corrected, and unexpected test error dialogs now fail
immediately. Tk recovery also covers the observed constructor-stage library error.
See [Scene operation](workflows/physical-waypoints.md#scene--beacons) and local
`artifacts/scene-ui-final-restored-20261113.json`.

**NOVEMBER 13 — TK TEST INITIALIZATION RECOVERY; AFFECTED CHECKS CLEAN:**
On verified AMD-DESKTOP, reproduced intermittent combined-run Tk bootstrap errors
despite intact installed Tcl/Tk files. Shared withdrawn-window test startup now
separates Tcl/Tk initialization and retries once in a fresh interpreter for the
specific startup errors, only when installed library files are present. Persistent
errors fail instead of becoming skips; the underlying native cause remains
unqualified. Also aligned the waiting-state test with inline coordinate validation.
The combined Replay, receipts, Edit/Undo, Explore, theme, recording, mailbox and
startup regression run passed **92 tests and 18 subtests, zero failures/skips**.
No production app code, global Python configuration or live game state changed.

**NOVEMBER 13 — EDIT WAYPOINT POLISH AND MEASURED REPLACEMENT:**
On verified AMD-DESKTOP/PID40452, Edit waypoint now keeps fields synchronized with
selection/add/load/Undo, protects unapplied drafts, validates coordinates inline,
and provides Reset fields and Enter-to-apply. Selection/boundary-aware controls,
height evidence and explicit measurement-loss messages make edits clearer.
Set selected to current and CLI `route update N --current [--name]` reuse fresh
player observation/receipt capture, retaining route order and checking tagged
zone context; no input is sent. CLI route list exposes selected/draft state,
update responses expose change details, and `route select --discard-draft`
explicitly abandons pending fields. Focused GUI/Undo/mailbox/frontend tests passed.
Live CLI recapture, coordinate edit, reorder and Undo restored each expected
document; original route/basis, player pose and absent checkpoint were preserved.
Normal and compact native captures were reviewed and the controls condensed to
retain useful route-list space. Evidence: `artifacts/edit-ui-live-verification-20261113.json`
and `artifacts/joey-waypoints-edit-final-{980,1120}-20261113.png`.
See [Edit operation](workflows/physical-waypoints.md#edit-waypoint).

**NOVEMBER 13 — JOEY D'S WAYPOINTS v1.1.0; REPLAY POLISH:**
On verified AMD-DESKTOP/PID40452, the app has a versioned title, custom transparent
red panda header/window artwork, and shared CLI branding. Existing launchers stay
compatible. Replay now explains Forward/Reverse/Resume readiness using the same
read-only cursor admission rules; Resume checks current unfinished-leg position
and measured height. Saved direction/count and a thin progress bar are visible.
Play/Resume always face before each leg in GUI and CLI. Manual Record and
Auto-walk + record are explicitly distinguished. Normal/compact native captures
were reviewed and clipped readiness text corrected. Focused pure, real-Tk/mailbox
and receipt checks passed, including wrong-height/off-leg Resume and face-first
playback with the direct-movement checkbox off; some combined Tk cases skipped
for the existing Tcl initialization issue. A live CLI two-point colocated playback
completed with zero turn/movement pulses, then correctly disabled completed Resume.
Original route/basis hashes, XYZ and absent active checkpoint were preserved.
Evidence: `artifacts/replay-ui-final-verification-20261113.json` and
`artifacts/joey-waypoints-replay-final-{980,1120}-20261113.png`.
See [Replay operation](workflows/physical-waypoints.md#replay).

**NOVEMBER 13 — ZONE ROUTE LIBRARY, HEIGHT CONTEXT AND OVERLAY RECOVERY:**
On verified AMD-DESKTOP/PID40452, the Library tab and attached CLI now support
named copies, import, search and candidate-zone filters. Legacy routes remain
unknown until explicitly tagged. Fresh candidate checks gate tagged route input;
a simulated mismatched-zone fixture refused live movement before input. Measured
and estimated height cues appear in the radar, beacons and CLI; passive guidance
does not confirm a measured point over one unit above/below the player from X/Z
alone. Flat-ground guidance passed live; upstairs/downstairs remains untested.
Overlay fixes recover native-hidden Qt windows, discard expired rows without
restarting the reader, correct lease/capture timing and remove synchronous disk
barriers from transient feedback. Final 40-second and 20-second foreground trials
accepted 1,687 updates with zero recorded clears, including short A/D turns and
zone refreshes. A later extended-session snapshot recorded one freshness clear
recovering in 46 ms: this is improvement, not universal flicker elimination.
Original seven-point route bytes and XYZ were preserved. Focused checks included
29 native tests, 185 Python overlay/height/guidance checks and eight real-Tk CLI
integration tests; two combined-run Tk checks skipped, not a full-repository gate.
See [operation](workflows/physical-waypoints.md#route-library-and-zone-context)
and the [updated roadmap](planning/five-hour-recorded-routes-2026-11-12.md).

**NOVEMBER 13 — REAL CLI MOVEMENT, STOP AND RESUME PASSED:**
On physical AMD-DESKTOP/PID40452, CLI Go moved 1.807438 units (0.007521 goal error).
Reverse playback was stopped after a walking pulse with checkpoint 1/2 and zero
post-STOP XYZ/yaw drift. CLI Resume completed 2/2, returning within 0.036622 units
of the start; body facing was restored within 0.269286 degrees. All 18 trial/
restoration pulses released, each requested hold <=150 ms. Two fresh final pose
samples were stationary. The original seven-point route, movement basis and
checkpoint state were verified unchanged, and normal app state was restored.
The STOP response exposed CP1252 versus UTF-8 output in the reader; machine JSON
now escapes Unicode, with a focused regression and 21 frontend tests passing.
All app/input actions used CLI; screenshots used the existing focus-neutral WGC
CLI probe. Evidence and limits are in the
[CLI roadmap](planning/five-hour-recorded-routes-2026-11-12.md#waypoints-cli--november-13)
and `artifacts/cli-real-movement-20261113/verification.json`.

**NOVEMBER 13 — WAYPOINT CLI IMPLEMENTED AND PHYSICAL ATTACHMENT CHECKED:**
On verified AMD-DESKTOP, `rr2-waypoints.cmd` controls the open Waypoints GUI
through an owned, PID/start/session-bound local mailbox. It exposes help/status,
route edits/files, radar/beacons, passive guide/trail, recorder, guarded movement,
playback, views and receipts. The GUI remains the reader/action owner; status
starts no extra sampler. JSON/exit codes, explicit decisions, terminal receipts,
Ctrl+C/STOP, queued-input cancellation and observed radar feedback are implemented.
A 53-command live check passed on physical PID40452: colocated Go/Face/Run/Play
used zero input pulses; passive guide reached complete, and the original seven-
point route remained byte-identical. Save/cancel races and queued STOP additionally
passed isolated real-Tk/mailbox tests with mocked game-facing operations. That
initial batch did not exercise moving trail export, Resume or nonzero movement;
the follow-up above covers the latter two.
See [commands, evidence and limits](planning/five-hour-recorded-routes-2026-11-12.md#waypoints-cli--november-13).

**20:57 EST NOVEMBER 12 — CAMERA-MOTION FLICKER FIXED IN EXERCISED CASE; BEACONS POLISHED:**
On AMD-DESKTOP/PID40452, 50-second camera-pan trials improved from 24 visible
freshness clears / 273 accepted updates to zero clears / 1,513 accepted updates.
Instrumented Qt paint events independently matched the latter count; mean sample
age fell from 112ms to 24ms. The normal GUI workflow then accepted 5,097 updates
with no TTL clears, retaining the expected foreground-loss hiding. Changes reuse
the native reader and Qt: bounded continuous stream, coherent-camera retries,
immutable executable pin, direct primitive painting, and coordination with the
helper's idle reader. Gold landmark / cyan NEXT / magenta target roles, short
beams, readable pills and stable label lanes replace the diagnostic-style field.
Position/body facing and camera return were independently checked; no movement
keys or playback were used. Basis, active progress and route cache are unchanged.
53 native and 101 distinct Python/GUI focused checks passed. See
[live evidence and limits](validation/waypoint-overlay-camera-2026-11-12.md).

**NOVEMBER 12 EVENING — WAYPOINT WORKSPACE REDESIGN; DESKTOP CONTROL STOPPED:**
On verified AMD-DESKTOP, the waypoint helper now has a shared navy/mint theme,
four workflow tabs (Replay, Edit waypoint, Scene & beacons, Activity), grouped
route controls and a clearer player-relative radar. STOP/F8 remains in the header.
The compact layout requests 971×784 pixels and supports a 980×740 minimum;
long status/filename fields wrap. Eighty-four distinct focused GUI checks and
ten map checks passed during development; final source compilation and withdrawn
fake launch passed. Offline previews use actual widget text/style/state and map
primitives, assembled into intended layouts. They are not native screenshots or
proof of allocated geometry. The running old helper has not been restarted to
show the redesign. Desktop control was explicitly stopped by Joey; the automation
session was reset. Do not resume screenshots, focus, input, native game checks or
helper restoration without renewed user authority. The daily HTML report includes
the evening results through 19:03 EST; its original chapters retain their initial
16:21 snapshot.

**19:03 EST NOVEMBER 12 — STORED NEARBY LANDMARK ROUND TRIP PASSED:**
The separate two-point Olaf bookmark route completed Forward at 0.229985 units
and Reverse at 0.094865 units from its saved start, with 16/19 pulses and
1,938/2,561 ms requested hold respectively. All pulses released, both independent
settled native samples had identical entity-position bits/body bearing, inspection
found no held inputs and the original movement-basis hash is unchanged. The main
seven-point route's genuine archived 7/7 checkpoint remains byte-identical. The
helper last displayed the two-point trial; restoring the main route is pending
because desktop control stopped. These are retained observations, not current
state claims. Evidence: `artifacts/nearby-bookmark-travel-40452/validation.json`,
Forward receipt `f0015e188ef04c8bb4d5c1fd4b414d82` and Reverse receipt
`d819b4d86de0425b96fa473592fa4460`.

**18:55 EST NOVEMBER 12 — SAVED NEARBY SAMPLES BECOME NAMED WAYPOINT BEACONS:**
New **Add nearby** uses the latest successful nearby Save view, or an explicitly
chosen retained `units-sample.json`, to list up to 18 stored candidate locations.
Add Selected preserves original XYZ/height, process epoch, unit key, entity,
source hash/time and optional independent name provenance. It uses normal route
editing, Undo and Save/Load; it sends no selection or movement. Browsing works
during idle observation, while adding still requires a fresh matching player and
ground height. Thirty-three combined receipt/loader/picker tests passed. Root's
actual AMD-DESKTOP GUI trial imported Olaf Bladstrom from PID51524 into a separate
two-point route on current PID40452, saved, undid and reloaded it. The selected
gold beacon was reviewed at the stored ground location in a fresh desktop image;
the Qt feed presented 209 frames over 47.41 seconds and Hide stopped it. Native
XYZ/body bearing and target remained unchanged; no held inputs were found. The
main route and byte-identical genuine 7/7 checkpoint are restored, basis unchanged.
GUI PID4388 is idle, markers/guide/nearby capture off. Source observations remain
historical candidates, with no live-follow, world-instance or clearance claim.
Evidence: `artifacts/nearby-bookmark-live-40452/validation.json`, reviewed
`overlay-pair/frame.png`, and marker summary `8ea0939feba944eb9cf3e1af1938805a`.

**18:39 EST NOVEMBER 12 — NUMBERED NEARBY SAMPLES PROJECT ONTO A SEPARATE CAPTURE VIEW:**
On AMD-DESKTOP/PID40452, actual Nearby units in 3D -> Save view -> Open 3D view
passed with the new **Later samples on capture** tab. Its distinct image copy
labels capture/scan UTC and temporal gaps; U-numbers link to the nearby table's
names, positions, pixel results and exact observation times. The fresh scan
examined 423 entries, retained 161 positions and displayed the nearest 18:
13 projected inside and five were withheld outside the view. Eight names were
available candidates; ten had explicit unavailable rows. This scan followed the
image by **1.4124951–1.4243389 seconds**, so the view is retrospective geometry,
not screenshot presence/freshness/occlusion proof. Admission checks a hashed WGC
receipt/image, full target/player identity, decoded XYZ/raw bits, stable matching
camera snapshots and the entire five-second association interval. Missing or
changed evidence withholds only this optional tab. Forty-three focused exporter
tests passed, including a real rounded-float32 regression found in root's retained
export. Root inspected the actual GUI tabs, verified the RRD and closed the viewer
normally; all owned viewer processes ended. Independent final pose, basis, cache
and genuine 7/7 checkpoint are unchanged, inspection found no held inputs, and
the optional checkbox is off. GUI PID44864 remains idle with the latest saved
view available. Evidence: `artifacts/waypoint-view-b211b5175f614ef884b0fca95500f80f/validation.json`,
with `scene-later-samples.png` and `scene-nearby-table.png` in that bundle.

**18:20 EST NOVEMBER 12 — CLOSE DURING PLAYBACK, SAVE AND EXPLICIT RESUME PASSED:**
On AMD-DESKTOP/PID40452, a separate renamed copy of the reviewed seven-point
courtyard route was played with an unsaved endpoint label. Normal helper close
stopped at genuine 3/7: 11 pulses / 1,503 ms requested hold, all released, with
zero independently measured XYZ/yaw drift. The save prompt appeared after cleanup;
Yes preserved the edit and closed the app. Default reopening restored the exact
3/7 checkpoint without input. Explicit Resume visited only Recorded 4/5/6 and the
renamed finish, completing at **0.09695962 units** with 21 released pulses /
2,618 ms requested hold, maximum 150 ms. Separate final native samples had zero
XYZ/yaw drift; inspection found no held inputs, and the movement basis is unchanged.
The original route and its byte-identical genuine checkpoint are restored; recent
history legitimately includes the saved trial. App PID44864 is idle, markers off.
Evidence: `artifacts/close-playback-live-40452/validation.json`; receipts
`artifacts/waypoint-run-147b60d3f3a042bc84d329f475c3f4ab.json` (close STOP),
`artifacts/waypoint-run-b3eb05b640bf41dcb84c16727ef0eb16.json` (Resume).

**18:12 EST NOVEMBER 12 — DEFAULT STARTUP NOW RECOVERS CACHED ROUTE'S ARCHIVE:**
The startup gap exposed by close acceptance is fixed. When no active checkpoint
exists, default cached-route restoration validates the route/receipts and selects
its matching archive only with fresh owner identity; unknown/stale identity defers
to the existing idle selector. Explicit route precedence and malformed active
checkpoint preservation remain intact; playback never starts automatically.
Eight focused new tests passed, with 36 startup/cache tests passing during the
combined development run. On AMD-DESKTOP/PID40452, root repeated explicit named
route startup -> normal close -> default startup. The main cache stayed byte-identical,
and the new app automatically restored the exact genuine 7/7 checkpoint, consuming
its matching archive. No reload click, game input or recalibration was needed.
GUI PID35100 is idle on the main route, markers off. Evidence:
`artifacts/cached-archive-startup-live-40452/validation.json`.

**18:10 EST NOVEMBER 12 — READABLE NEARBY SAMPLES TAB REPLACES NAME CLUTTER:**
The pinned Rerun viewer now uses its built-in document tab for a compact nearby
table: candidate name, direct distance, XYZ and lossless key, followed by separate
position/name UTC receipts and unavailable reasons. Unit names remain in 3D entity
metadata but their text starts hidden, clearing the route scene. The screenshot
remains the default tab; exports without unit samples keep their prior layout.
Thirty-seven exporter tests passed in the visualization environment. Root exported
the retained PID40452 evidence without new game reads, verified the new RRD, then
opened the actual viewer and inspected all 18 rows, 16 names and both cache-miss
reasons. The viewer closed normally; its owned processes ended. Evidence:
`artifacts/waypoint-view-2fc85909747547b38581791abb744acb/nearby-table-validation.json`,
with `view-nearby-table.rrd` and reviewed `scene-nearby-table.png` in that bundle.

**18:07 EST NOVEMBER 12 — NORMAL CLOSE PROTECTS UNSAVED BEACONS:**
Close now latches STOP, waits for worker/foreground cleanup and the owned marker
child, then offers Save / No / Cancel for dirty routes. Cancel or failed/cancelled
Save keeps the stopped app and edits; repeated close cannot open duplicate prompts.
Ten focused close tests passed, plus the 12 existing recording/marker tests.
On AMD-DESKTOP/PID40452, actual Cancel kept a reordered named landmark and Undo;
a second close followed by No exited normally without overwriting its source/cache.
Load recent restored the byte-identical original 7/7 checkpoint. No game input was
sent. This trial exposed a separate default-startup gap: the cached route loaded
but its intact archived checkpoint was not automatically promoted. Fixing that
path is next; the archive itself was preserved and explicit reload recovered it.
GUI PID70024 is idle on the main route, markers off. Evidence:
`artifacts/unsaved-close-live-40452/validation.json`.

**17:57 EST NOVEMBER 12 — NEARBY NAME/SCENE RETRIEVAL SURVIVED FULL RIFT RESTART:**
On AMD-DESKTOP, normal Exit Game ended PID51524; Glyph launched PID40452/start
`639301206978915233`, HWND9246620. The same app PID13008 reconnected automatically
with Atank's identical XYZ, 0.000579-degree body-bearing difference and unchanged
movement basis. Genuine 7/7 forward progress and route cache remain byte-identical.
The existing BlackBox helper restored DISPLAY5 with the original 1280x720 client;
startup LuaPad/rewards/casting panels were closed through their normal controls.
Fresh actual Save view -> Open 3D view retained 18 unit positions and **16 name
candidates**, with two cache misses. All 18 entity addresses differ from the old
process: this acquisition resolved new owners rather than reusing saved pointers.
The bounded scan examined 416 entries / 154 positions. WGC projection aligned all
seven route points; the RRD verified and actual named viewer display passed.
The viewer closed normally; no owned viewer processes or held inputs remain.
No movement/attack was sent. App is idle on the main route, markers/unit option off.
Evidence: `artifacts/unit-names-restart-2026-11-12/validation.json`; bundle
`artifacts/waypoint-view-2fc85909747547b38581791abb744acb/`, including
`scene-named-units-restarted.png`. This is one reproduced same-build recovery case,
not general restart reliability, API naming, passive freshness or world-instance proof.

**17:50 EST NOVEMBER 12 — NEARBY NAME CANDIDATES WORK IN THE SAVED 3D VIEW:**
On AMD-DESKTOP/PID51524, actual Nearby units in 3D -> Save view -> Open 3D view
retained 18 nearby positions and eight name candidates; ten cache misses stayed
generic points. The scan examined 420 entries and found 158 position candidates.
Names were acquired separately over 0.475 seconds and enter Rerun as label-only
updates at their actual row times, preserving the older XYZ timestamps. Exact
epoch/player/key/entity, hashes and acquisition order are checked; bad optional
names preserve unit geometry. Names crossing the next scan are withheld.
Fifty-nine focused backend/exporter tests passed in the visualization environment.
The RRD passed upstream verify; actual viewer inspection/zoom showed the named
points and paired screenshot. A painted screenshot was retained through the
pinned ViewerClient; the viewer closed normally and its owned processes ended.
WGC sent no input/focus change. Native player pose/basis and genuine 7/7 checkpoint
are unchanged. GUI PID13008 is idle on the main route, markers and optional unit
capture off. Evidence:
`artifacts/waypoint-view-2eb2952a1f2447e9a6dbda8105af9353/validation.json`,
preview `scene-named-units.png` in that bundle. This is independent candidate data,
not screenshot-aligned unit marks, current XYZ, classification or world/terrain proof.

**17:44 EST NOVEMBER 12 — EXPLICIT NEARBY UNIT NAMES RETRIEVED WITHOUT SELECTION:**
On AMD-DESKTOP/PID51524, the new `unit-names` physical read resolved 18 exact keys
already returned by a fresh bounded position sample. Eight returned template
base-name candidates: six **3rd Guard Soldier**, **Olaf Bladstrom** and
**Ekkzell Klamert**; ten honestly returned cache misses. Native acquisition took
0.461 seconds, wrapper 0.724 seconds. The existing exact-key/TLS/template reader
is reused with dictionary payload off, one lease, aggregate 2 MiB read budget and
cooperative three-second wall budget. It sends no selection/input or new scan.
Names retain independent row times, entity/key and source hash; they do not make
the earlier XYZ current or qualify classification, API names, passive freshness
or restart durability. Twenty-two native and 72 Python focused checks passed.
The idle helper was normally closed before the build; RIFT remains running and
the main genuine checkpoint is preserved. Saved-3D name integration is in progress.
Evidence: `artifacts/loaded-unit-names-51524-first/names-wrapper.json` and
`positions-wrapper.json` in that directory.

**17:37 EST NOVEMBER 12 — SAVED LANDMARK GUIDE WORKS WITHOUT PLAYBACK:**
Select a measured saved point, enable **Guide selected marker**, then Show markers.
The pinned point gets a gold named edge cue with direct distance when off-screen;
behind-camera points get text without an invented direction. Cyan NEXT retains
precedence for the same point; this feature never creates or changes progress.
On AMD-DESKTOP/PID51524, the actual named guard trial showed its ground beacon,
off-screen arrow, behind-camera text and restored beacon. The 200.31-second Qt
child accepted 921 presentations from 947 stream rows; retained desktop composites
independently show those states. Hide stopped both owned processes. Camera-only
input left native XYZ/body bearing and basis unchanged; original camera bearing
and projection bits were restored. The main route/cache and byte-identical 7/7
checkpoint are restored, GUI PID25656 is idle, markers and guide option off.
Seventy-six feed/presenter/Qt checks and 15 launcher/GUI checks passed.
Evidence: `artifacts/landmark-guide-live-51524/validation.json`; images:
`artifacts/landmark-guide-edge-close-51524/first.png`,
`artifacts/landmark-guide-behind-51524/first.png`,
`artifacts/landmark-guide-restored-51524/last.png`.
Display only; world instance, terrain, occlusion and reachability remain unqualified.

**17:29 EST NOVEMBER 12 — UNSAVED ROUTE SWITCHING PROTECTS EDITS:**
Load and Load recent now ask whether to save a dirty route before replacing it.
Cancel, cancelled Save As and failed saves preserve the route, association,
checkpoint/cache and Undo; invalid destinations are rejected before prompting.
Eight new focused tests and 14 existing edit/Undo tests passed. On AMD-DESKTOP,
actual Cancel retained a reordered named landmark and Undo; explicit No then
loaded the original route and restored its byte-identical genuine 7/7 checkpoint.
The named source file was untouched; no game input was sent. GUI PID62500 is idle,
markers off. Evidence: `artifacts/unsaved-route-live-51524/validation.json`.

**17:24 EST NOVEMBER 12 — NAMED TARGET WAYPOINT SAVED AND RELOADED:**
On **AMD-DESKTOP/PID51524**, Add Target now reuses the existing native template
name reader and labels the measured point **3rd Guard Soldier**. Save Route and
Load recent preserved its XYZ, exact target key, and separate name/position
sources; Save view placed the named gold beacon at the guard's foot circle.
The read-only wrapper also followed selection to **Elite Practice Dummy** with
a different exact key, then refused a cleared selection. Names remain cache-only
base-name candidates: broader naming, passive freshness and full restart are
unqualified. Lookup is explicit on Add Target, bracketed by fresh target poses;
unavailable names keep the generic label, while changed targets reject the add.
Seventy-three focused tests passed. No movement or attack was sent in this trial.
The original seven-point route/cache and byte-identical genuine 7/7 forward
checkpoint are restored; independent native XYZ/bearing and movement basis are
unchanged. GUI PID4548 is idle with markers off. Evidence:
`artifacts/named-target-waypoint-51524/validation.json`, named projection
`artifacts/waypoint-view-350101e3ce774c879523c56bf1ffbbdf/projection/waypoints.png`.

**17:07 EST NOVEMBER 12 — GENUINE STOP CURSOR SURVIVES ROUTE SWITCHING LIVE:**
On **AMD-DESKTOP/PID51524**, desktop-tool F8 stopped forward playback at 2/7,
with five released pulses and zero independently measured post-STOP drift. Normal
helper restart with the alternate four-point route archived that genuine cursor;
Recent routes restored the original seven-point route and byte-identical 2/7
forward checkpoint. Explicit Resume visited only Recorded 3-7, completing at
0.06794182-unit endpoint error with 26 released pulses / 3,364 ms requested hold.
Separate final samples showed zero XYZ/yaw drift; inspection found no held inputs,
and the movement basis remained unchanged. First desktop-tool STOP click instead
triggered foreground loss; its receipt is accurately retained as a halt.
GUI PID50532 is idle on the original route with genuine 7/7 forward completion;
markers are off. Evidence: `artifacts/route-switch-live-51524/validation.json`,
`artifacts/waypoint-run-dc167877457d4311abe10013d8aa160c.json`.

The pinned Rerun ViewerClient also produced a reviewed complete paired 3D/image
PNG using an owned loopback headless viewer and repeated painted-screenshot
requests. `loading=[]` alone did not guarantee image assets were painted; this
is a useful pilot workflow, not a general readiness proof or changed default.
Preview: `artifacts/waypoint-view-36c62fcf466947ceb889b5fd214e651b/scene-viewer-paint-3.png`.
Owned diagnostic viewer processes were stopped; the actual GUI viewer had already
been closed normally after the earlier scene acceptance.

**16:50 EST NOVEMBER 12 — NEARBY UNIT SAMPLES WORK IN THE SAVED 3D SCENE:**
On **AMD-DESKTOP/PID51524**, the new unchecked-by-default **Nearby units in 3D**
control passed actual Save view -> Open 3D view acceptance. A bounded native scan
examined 412 entries and found 150 positions; the nearest 18 nonself candidates
within 35 units appear in Rerun beside the route, camera rays and retained image.
Each point keeps its original row timestamp and lossless key; source hashes,
capture epoch/player and coverage are checked. No unit marks are placed onto the
screenshot, and these samples do not establish terrain, obstacles, classification,
passive freshness or world instance. Optional scan failure preserves the core view.
Thirty exporter, 23 backend and three GUI tests passed. RRD verification and
actual viewer zoom worked; the viewer closed normally. WGC capture sent no input
or focus request; player pose, basis and original route cache remained unchanged.
GUI PID46196 is idle, markers off, with the original seven-point route. Evidence:
`artifacts/waypoint-view-36c62fcf466947ceb889b5fd214e651b/validation.json`.

The saved target point also passed actual Qt overlay acceptance after clearing
the game target: its static gold Point 8 beacon remained visible, with the
dynamic target option off. Hide stopped the presenter, and the original route
was reloaded. Composite proof:
`artifacts/static-target-beacon-51524-cleared/last.png`; that directory's
`validation.json` retains counts, foreground withholding and unchanged pose/cache.

**16:37 EST NOVEMBER 12 — STATIC TARGET BEACON SAVED AND VISUALLY VERIFIED:**
On **AMD-DESKTOP/PID51524**, actual Add Target -> Save view retained the friendly
guard's measured XYZ and exact key `9223372045797034558` separately from Atank's
identity. The eighth beacon appears at the guard's foot circle, pixel `(962,321)`;
all eight points render and the RRD passed upstream verification. WGC capture
preserved focus and sent no input; the trial selected a friendly target but sent
no movement. Atank's native XYZ raw bits/body bearing and movement basis remained
unchanged. Load recent restored the original seven-point file and byte-identical
cache. The active checkpoint was absent before this trial and remains absent;
Resume is disabled, and no substitute completion cursor was created. GUI PID67092
is idle with markers off. Evidence:
`artifacts/waypoint-view-a07ef160cdd34d5f9465b13e372c44fb/validation.json` and
`projection/waypoints.png`. Static position only; live-follow, passive freshness,
world instance, terrain and occlusion remain unqualified.

Saved-route switching now archives genuine checkpoints by geometry and stable
host/build/player, restoring exact direction/cursor/start after fresh identity.
Editing and Undo do not resurrect invalidated progress. Ninety-seven focused
progress/GUI checks passed; commit `e12a0f0` is pushed. A separate startup fix
validates the full stored v1 checkpoint before preferring its route over the
last-route cache; malformed hash/start falls back, while unknown current identity
preserves genuine saved state with Resume disabled. Thirty focused startup/window
checks passed. These are individual focused suites, not cumulative daily totals.

**16:04 EST NOVEMBER 12 — USER RESTART REBOUND WITHOUT RECALIBRATION:**
On **AMD-DESKTOP**, Joey recovered another black-client episode by reloading
RIFT. Old PID17212 ended; PID51524/start639301139727197117/HWND36770560 is freshly
admitted with the same executable build and Atank key. The readiness check reused
the unchanged movement basis; native XYZ is unchanged and the original genuine
7/7 reverse checkpoint is restored. App PID70220 now shows PID51524, the original
seven-point route and live pose, with markers off and playback idle. No movement
or focus request was sent by the readiness/native reads. Binding evidence:
`artifacts/user-restart-51524-cc4057b6/binding.json`.

Add Target also now retains static measured XYZ plus lossless targetKey, separate
from observing-player identity. Thirty focused tests passed; the actual pre-restart
button saved the friendly guard with 8/8 measured heights and kept the 20-unit
movement limit. Its paired capture was interrupted by physical Escape, so that
specific visual acceptance remains pending. Incident notes/config backup:
`artifacts/rift-black-client-2026-11-12-1557/`; no cause or capture-library blame is
established. Our owned helper was closed during the user's restart and original
checkpoint restored byte-for-byte before rebinding.

**15:51 EST NOVEMBER 12 — SAVE CURRENT NOW PRODUCES USABLE 3D BEACONS:**
On **AMD-DESKTOP/PID17212**, Save Current retained fresh native XYZ/source/
identity/time rather than discarding height. Root appended one point to the
seven-point route: Save view rendered all eight and Rerun passed verification.
The live Qt overlay displayed Point 8 at Atank's feet, confirmed in a desktop
composite. Independent observations retain original epochs/route intervals;
they do not fabricate a continuous recording. Typed/map points remain unknown-
height. Coordinate edits invalidate only that point's receipt; Undo restores it.
Sixty-one focused measurement/edit/recording/playback/backend tests and 29 feed
tests passed. Hide stopped owned children; pose/basis/cache were unchanged, and
the genuine original 7/7 reverse checkpoint was restored byte-for-byte after this
no-input edit trial. Evidence:
`artifacts/measured-waypoint-trial-17212-69dcd609/validation.json`,
`sampled-current-markers.png` there, and
`artifacts/waypoint-view-535de4776556469ab5902782e54a5b1f/`.

**15:35 EST NOVEMBER 12 — 3D VIEW NOW SHOWS NATIVE CAMERA VIEW RAYS:**
On **AMD-DESKTOP**, retained PID17212 evidence exported through the actual Rerun
SDK with the optical eye, four screen-corner rays and their display-plane loop.
Root reviewed the paired 3D/screenshot render and upstream verification passed.
The inverse uses the working native matrix X/Y/W rows and an explicit clip-W
display extent of 20, without assuming FOV, scene depth or game clipping planes.
Missing/invalid optional geometry preserves the route export and clears old
camera geometry. All 22 exporter tests passed in the visualization environment;
default Python passed 17 and skipped the five NumPy-only checks. No new live read
or game input occurred. Preview: `artifacts/rerun-camera-rays-17212-labelled.png`;
recording: `artifacts/rerun-camera-rays-17212-labelled.rrd`.

**15:30 EST NOVEMBER 12 — RECENT ROUTES AND ONE-CLICK 3D VIEW WORK LIVE:**
On **AMD-DESKTOP/PID17212**, Recent routes / Load recent restored the actual
saved route and its genuine 7/7 reverse checkpoint. The picker retains eight
local source paths in the existing cache. After Save view, Open 3D view launched
the optional Rerun viewer with the real XYZ route, actor bearing and screenshot;
a second click refused a duplicate. The viewer closed normally, its recording
passed upstream verification, basis/checkpoint hashes stayed unchanged and no
game input was sent or held. Thirty-six focused GUI/launcher checks passed.
Receipt: `artifacts/route-controls-17212-validation.json`; bundle:
`artifacts/waypoint-view-9bc30e0b429a4e788d6487e3a1fd931b/`.

**15:22 EST NOVEMBER 12 — SAVED VIEWS RETAIN FRESH ZONE CANDIDATES:**
On **AMD-DESKTOP/PID17212**, the actual focus-neutral Save view click retained
fresh zone reads before and after the existing image/native bracket, with exact
identity/source hashes and matching route actor. Both returned
`z487C9102D2EA79BE`; comparison is `matching-candidates`, world instance remains
unavailable. Changed resolved zone/player candidates withhold projection; missing
optional context leaves capture usable. The reviewed image contains all seven
route markers, Rerun passed upstream verification, and no game input/focus change
occurred. Pose and movement basis remained unchanged; checkpoint remains 7/7
reverse. Twenty focused backend tests passed. Bundle:
`artifacts/waypoint-view-22b4dcfd927a4786b53dae82849bd851/`.

**15:13 EST NOVEMBER 12 — SAVE VIEW NOW PRESERVES FOCUS BY DEFAULT:**
On **AMD-DESKTOP/PID17212**, guarded WGC capture recovered after the normal game
relaunch and worked with RIFT background throughout. The waypoint GUI now defaults
to that focus-neutral path; Bring RIFT forward for capture explicitly selects the
proven desktop mode, without automatic fallback. The actual default Save view
click preserved foreground HWND126556074 (app PID9656), rendered all seven markers,
retained a stable native bracket and saved a Rerun file that passed upstream
verification. Capture/bracket elapsed 2.906 s; basis and 7/7 reverse checkpoint
hashes were unchanged. All 20 affected GUI/backend/coordination checks passed.
Receipt: `artifacts/wgc-save-view-17212-validation.json`; bundle:
`artifacts/waypoint-view-9b60d7950aa949f5beaa52ce597a9334/`.

**15:07 EST NOVEMBER 12 — ZONE-CONTEXT RETRIEVAL EXPOSED AND REPRODUCED:**
On **AMD-DESKTOP/PID17212**, `physical_rift.py --read-native zone-context` now
wraps the existing bounded, read-only zone-seed command. It retains source/hash,
checks process/build identity and invocation-time freshness, and preserves
candidate/unavailable status and lossless keys. The fresh result matched retained
PID69312's raw key `1216123138`, child key `650763347` and zone candidate
`z487C9102D2EA79BE` across the intervening genuine restarts; native acquisition
took 45.8844 ms. This is one reproduced retrieval case, not API/changed-zone/
passive-freshness or world-instance qualification. No route binding or new scan
was added. All 71 focused wrapper/selection/facing/unit-position checks passed.
[Usage and evidence](workflows/physical-world-screen.md#native-zone-context-candidate).

**15:02 EST NOVEMBER 12 — OFF-SCREEN NEXT CUE PASSED; GENUINE RESUME COMPLETE:**
On **AMD-DESKTOP/PID17212**, a saved NEXT point outside the actual camera viewport
now gets a cyan edge chevron and direct horizontal distance. Behind-camera points
get text without a guessed direction; finished/missing/invalid progress produces
no cue. Root confirmed reverse point 7 with zero pulses, then stopped genuinely
at 1/7. A camera-only zoom/pitch trial displayed normal NEXT 6, downward edge cue,
behind text and normal ring again: 1,113 presentations over 237.05 seconds.
Position raw bits/body bearing were unchanged during that camera trial.
Explicit Resume then completed the six remaining reverse legs: 0.08283-unit
endpoint error, all 36 bounded receipts completed/released, max requested hold
150 ms, total 4,691 ms. Independent final samples settled identically; no held
inputs remained, basis unchanged. Genuine current progress is **7/7 reverse**.
Sixty-one focused feed/presenter/progress tests passed. App PID74016 is idle,
markers stopped. [Evidence and usage](workflows/physical-world-screen.md).

**14:48 EST NOVEMBER 12 — OPTIONAL SELECTED-TARGET BEACON PASSED LIVE:**
On **AMD-DESKTOP/PID17212**, the existing waypoint overlay can show a selected unit
as a magenta diamond/beam and distance label, using the existing bounded target
lookup and camera bracket. Enable Include selected target in markers before Show;
the stream option is off by default. A nearby friendly guard projected at 7.4406
native units. Root observed the real GUI checkbox, appearance on selection and
removal on clearing while the route continued. The GUI child presented 606 frames
in 140.76 s, then Hide ended `stop-requested`; both owned child processes were
absent. Position raw bits/body bearing, basis and 7/7 checkpoint remain unchanged;
fresh inspection found no held inputs. Native focused checks: 28 passed; affected
Python checks: 62 passed. Root review also fixed malformed-base fallback repair
and expiration during painting. This is display evidence, without world/zone,
passive target freshness, occlusion or terrain/clearance qualification.
App PID74016 is idle, target cleared, markers stopped. Evidence and usage:
[world-to-screen workflow](workflows/physical-world-screen.md).

**14:31 EST NOVEMBER 12 — SAVE VIEW / OPEN VIEW PASSED LIVE:**
On **AMD-DESKTOP**, normal RIFT exit/relaunch restored the black game surface.
Old PID38136 was observed absent before launch. New PID17212/start
`639301085113535239` entered Atank on Deepwood; same app PID63468 reconnected and
retained the route, 7/7 checkpoint and unchanged basis. Existing BlackBox helper
restored DISPLAY5 placement. Actual Save view saved all seven projected markers,
exact-hash native copies, original image, projection JSON/PNG and optional Rerun:
capture 2.050 s, native bracket 0.790 s, desktop event age 13.90–15.28 ms.
Root reviewed the image, upstream `rrd verify` passed, and actual Open view opened
that projection in the existing image viewer. No game keys were sent.
Bundle: `artifacts/waypoint-view-47cf972e13854170a84dc5852db072e5/`.
Independent final inspection found no held inputs. Position raw bits and body
bearing match pre-restart; basis hash and parsed checkpoint are unchanged.
Receipt: `artifacts/save-view-restart-17212-validation.json`.
The isolated windows-capture 2.0.1 pilot also captured a reviewed game image in
1.066 s without focus change; its whole-window result remains a diagnostic without
client mapping/native bracket/fresh-render proof. Nine injected checks pass.
The prior chrome-only frame exposed and prompted an interior-quality check.
The goal remains active through **19:44 EST**.

**14:25 EST NOVEMBER 12 — SAVE VIEW CANDIDATE; CAPTURE CURRENTLY WITHHELD:**
On **AMD-DESKTOP/PID38136**, the updated waypoint app PID63468 exposes Save view
and Open view. The real Save view click focused only the pinned RIFT window,
rejected a blank desktop image, returned controls to idle and kept Open view
disabled. Earlier capture timed out without an advancing event. A fresh window
screenshot is black; existing BlackBox placement recovery succeeded but did not
restore visible game pixels. No game keys were sent, inspection found no held
inputs, basis SHA is unchanged and the genuine checkpoint remains 7/7.
The backend retains route/native/hash/projection evidence and optional offline
Rerun on success; 58 affected tests pass. Live success is not yet established.
The retained earlier PID38136 desktop pair exported through the real Rerun SDK
and passed its file verifier. Rendering that same file again showed all seven
3D route points/line and actor/bearing beside the screenshot/projections; the
first headless preview had captured before the world entities loaded.
Receipts: `artifacts/waypoint-view-f781b1a5bcd64524b6988b2cd0741533/`,
`artifacts/save-view-38136-refusal-validation.json`,
`artifacts/rerun-desktop-pair-38136-first.rrd`,
`artifacts/rerun-desktop-pair-38136-repeat-preview.png`.
The GitHub review selected windows-capture 2.0.1 for an isolated exact-HWND pilot;
geometry tools remain deferred until their required source data exists.
[Decisions and sources](reference/third-party-workflow-tools-2026-11-12.md).

**13:59 EST NOVEMBER 12 — FIRST-SHOW SCALING FIXED; ACTIVE OVERLAY RESTART PASSED:**
On **AMD-DESKTOP**, a real 125% process-scale probe exposed one prematurely scaled
first Qt frame. Image admission now waits for logical/physical size agreement;
the fixed run presented 26 correctly sized frames, with all seven anchors within
two pixels and foreground preserved. Actual mixed-DPI monitor transition remains
untested. Root also normally exited RIFT PID60384 while its marker feed was open:
the feed self-stopped with `target-process-ended`, without waiting for reconnect.
New PID38136/start `639301065710306685` has unchanged XYZ/optical bearing, negligible
body delta and byte-identical basis/checkpoint. Same app PID60252 reconnected;
explicit Show displayed completed green markers (147 frames/40.1 s), and Hide
stopped the child. No movement keys were sent; inspection found no held inputs.
Sixty-three focused checks passed. [Details and evidence](workflows/physical-world-screen.md).
App is idle at genuine 7/7 forward, markers stopped, RIFT on DISPLAY5.
Final current display metadata has DISPLAY5 at `(-1920,357)-(0,1437)` rather than
the earlier Y=6 origin. The helper centered the client at `(-1920,404,1920,1009)`;
DXGI confirms it fits wholly, with the same local crop. Cause of the origin change
is unknown; no display settings were changed by the agent.
Extended goal remains active through **19:44 EST**.

**13:49 EST NOVEMBER 12 — PROGRESS-COLORED WORLD BEACONS WORK:** On
**AMD-DESKTOP/PID60384**, the live Qt overlay now reads the existing validated
checkpoint: cyan/thicker NEXT, green completed, muted-gold pending, preserving
original numbers in reverse. Missing/mismatched checkpoints retain ordinary
markers; these are saved progress labels, not movement/terrain authority.
Root captured actual NEXT 2/completed 1 during GUI replay and observed all-green
completion. Final error 0.04443, all 35 pulses released, 4,657 ms requested hold.
Feed: 576 presentations/143.1 s, 93 withholdings, clean Hide; two final poses had
zero XYZ/yaw drift and inspection found no held inputs. Forty-seven focused
checks passed. [Usage and evidence](workflows/physical-world-screen.md).
App PID60252 is idle at genuine 7/7 forward, markers stopped. Atank is
`(7421.630371,863.586548,2940.943848)`, body bearing `59.81955` degrees.
Extended goal remains active through **19:44 EST**.

**13:42 EST NOVEMBER 12 — GUI PLAY/F8/RESUME WITH QT MARKERS VERIFIED:** On
**AMD-DESKTOP/PID60384**, recorded Play/Resume now keep the owned Qt beacons.
Root saw actual beacons during GUI reverse turning; F8 stopped input and closed
the child, preserving 1/7. Show + Resume then ran only Recorded 6 through 1:
0.05944-unit final error, 27 released pulses, 3,626 ms requested hold, each at most
150 ms requested. The marker feed displayed 258 frames over 71.5 s with expected
foreground/staleness withholding; Hide stopped it. Two final poses showed zero
XYZ/yaw drift and inspection found no held desktop inputs. Forty-three focused
GUI/marker/playback-state/connection tests passed. Receipts and usage:
[projection workflow](workflows/physical-world-screen.md). App PID77652 is idle
at genuine 7/7 reverse; Atank is `(7421.620117,863.586548,2941.043457)`, body bearing
`-29.84201` degrees. All marker children are stopped; source route/basis preserved.
The optional Rerun exporter and the fenced capture diagnostic are pushed. Extended
goal remains active through **19:44 EST**.

**13:40 EST NOVEMBER 12 — RERUN OFFLINE VIEWER WORKS; PLAYBACK/OVERLAY COEXIST:**
On **AMD-DESKTOP**, GitHub research produced an optional pinned Rerun 0.43.1
exporter using existing recorded routes and verified native/WGC sources. A real
`.rrd` passed upstream verification and root reviewed the actual headless render:
3D route/player beside the retained RIFT screenshot with projected points.
Sixteen focused exporter/projection tests passed. Usage and limitations:
[third-party tools](reference/third-party-workflow-tools-2026-11-12.md).
Separately, full seven-point CLI playback ran alongside the Qt feed: 35 released
pulses, 4,593 ms requested hold, 66.947 s, endpoint error 0.04649 units. The feed
presented 303 frames in 91.0 s; 38 withholdings were recorded (latest expired row).
Two settled native poses showed zero XYZ/yaw drift; desktop inspection found no
held inputs. Receipts: `artifacts/waypoint-run-086261cb6e1b424ca4e30b7eb9dfd586.json`,
`artifacts/qt-playback-concurrent-60384-overlay.json` and
`artifacts/qt-playback-concurrent-60384-settled.json`. GUI Play/Resume coexistence
is implemented with STOP also closing markers; focused checks/live acceptance
are in progress. Current Atank is at the recorded end, bearing 63.11642 degrees;
all owned marker children are stopped. Extended goal continues through 19:44 EST.

**13:32 EST NOVEMBER 12 — NEW-PROCESS PROJECTION AND FENCED DXCAM EVENT:** On
**AMD-DESKTOP**, normal full RIFT exit/relaunch changed PID69312 to PID60384.
Atank's XYZ stayed identical, body bearing differed by 0.00042 degrees, and saved
7/7 reverse progress and movement basis remained byte-identical. The same waypoint
app automatically reconnected; explicit Show launched the pinned Qt child and
Hide stopped it after 194 presentations in 57.8 seconds. Withholding occurred
while RIFT lacked foreground or samples expired; continuous rendering is not
claimed. A redundant GUI cached-pose gate was removed because this read-only
child obtains its own fresh target/player/camera rows. Actual new-process Show/Hide
passed, and 18 focused pair/marker tests passed. Fresh WGC bracket:
`artifacts/qt-restart-wgc-observation-60384.json`; marker summary:
`artifacts/waypoint-markers-summary-c00e8ebf22b648808ba68acd591bfcb9.json`.
The new fenced DXcam/native pair succeeded with 5–7 ms backend-event age bounds,
not a fresh-game-render guarantee. GitHub research also selected an optional
offline Rerun visualization pilot; exporter/runtime review is pending. See the
[tool reference](reference/third-party-workflow-tools-2026-11-12.md).
Goal remains active through **19:44 EST**; simultaneous playback is still pending.

**13:15 EST NOVEMBER 12 — MATURE THIRD-PARTY TOOLS ADOPTED:** On **AMD-DESKTOP**,
GitHub/official-source review selected PySide6-Essentials 6.12.0 for the preferred
overlay and DXcam 0.3.0 for a bounded persistent-capture diagnostic. Both are
installed in ignored `.local/overlay-venv`; requirements are pinned. The real Qt
GUI Show/Hide run displayed 685 frames and stopped cleanly; a camera drag through
the marker area changed the view 8.59424 degrees without moving/turning Atank.
DXcam captured RIFT plus Qt markers on the exact DISPLAY5 crop: 30 frames,
0.509 s cold initialization, 17.27 ms median warm wait, 1.93 s acquisition/checks.
Its report remains explicitly diagnostic: no camera bracket or verified timestamp
age yet. Root reviewed the actual images and 63 focused checks passed. See
[tool choices and receipts](reference/third-party-workflow-tools-2026-11-12.md).
Existing guarded WGC remains authoritative. Goal continues through **19:44 EST**;
full-RIFT-restart qualification for Qt and simultaneous playback are still pending.

**12:53 EST NOVEMBER 12 — RESIZE QUALIFIED; WINDOW RECOVERED:** On **AMD-DESKTOP**,
the live overlay followed 1600x900 to 1920x1009 in one uninterrupted run: 60 frames,
one expected geometry-change withholding, foreground preserved. The compact,
separated labels also passed live review and 19 presenter tests. A later desktop-
tool title-bar drag moved RIFT off-screen; the existing BlackBox helper recovered
normal rendering on `\\.\DISPLAY5`, with client rect `(-1920,53,1920,1009)` and
unchanged Atank XYZ/body bearing. Avoid that desktop-tool placement method; use
the existing recovery path. Exact evidence and origin caveat are in the
[projection guide](workflows/physical-world-screen.md). Mixed-DPI and full-restart
overlay qualification remain next. Goal remains active through **19:44 EST**.

**12:39 EST NOVEMBER 12 — CAMERA TRACKING AND EVERYDAY MARKER BUTTONS:** On
**AMD-DESKTOP**, a camera drag through a painted marker reached RIFT, changed its
optical bearing by 17.18897 degrees and left Atank's XYZ/body bearing unchanged.
Settled markers followed the new view. The per-row-lease overlay displayed 504
frames in 86.7 seconds without reported failures, then its owned stop file closed
it. Six competing native reads also completed in 0.325–0.683 s; one stale overlay
row was correctly withheld in that separate test. The waypoint window now has
Show/Hide markers: actual buttons launched a pinned child, displayed 101 frames
and stopped it cleanly. The affected GUI/lifecycle tests passed 50 cases and
native stream/focus tests passed 98. Usage and exact receipts are in the
[projection guide](workflows/physical-world-screen.md). Resize/DPI/full-RIFT-restart
qualification, marker label collisions and simultaneous playback remain next;
the GUI currently stops markers before automated movement/recording. Goal remains
active through **19:44 EST**. No occlusion or obstacle-clearance claim is made.

**12:26 EST NOVEMBER 12 — LIVE WAYPOINT OVERLAY:** On **AMD-DESKTOP**, the native
camera stream and owned Win32 overlay now display the recorded route directly
over RIFT without taking foreground or moving its window. A 30-second trial
presented 245 frames with zero reported failures; a separate desktop-captured
52-frame trial preserved foreground/geometry on every frame and observed at most
0.134 seconds of presentation age. Root reviewed real transparent rings/beacons
over the game. The initial Tk shell was replaced after live startup exposed a
foreground-stealing first wrapper. Native stream/focus controls are pushed in
`3de8bcb`; overlay usage/evidence are in the
[projection guide](workflows/physical-world-screen.md). Camera pan, actual click
routing, geometry/restart changes and everyday GUI integration are next. Occlusion,
terrain, world identity and obstacle clearance remain unqualified. The extended
goal remains active through **19:44 EST**.

**FIRST WORLD-TO-SCREEN RESULT, NOVEMBER 12 — EXTENDED GOAL ACTIVE:** On
**AMD-DESKTOP**, the existing camera/matrix projector and stable WGC bracket now
feed a small offline marker renderer. A fresh PID69312 capture displayed all seven
recorded waypoint ground markers and +1.5-Y beacons; the player crosshair aligned
with Atank's feet at frame `(960.00,599.39)`. Renderer/projection/frame tests passed
31 cases; root reviewed and ran the actual capture. This is a saved-frame
candidate, not yet a live overlay or occlusion/obstacle result. See
[the projection guide](workflows/physical-world-screen.md). Goal remains active
through **19:44 EST / 00:44 UTC November 13**. Next: camera/window variation checks
and a no-focus click-through overlay, reusing the same projection path.

**11:44 EST NOVEMBER 12 — GOAL EXTENDED EIGHT HOURS; WORLD-TO-SCREEN NEXT:** On
**AMD-DESKTOP**, Joey extended the active goal through **19:44 EST November 12 /
00:44 UTC November 13**. Do not stop at the original 11:56 EST deadline. The next
priority is verified 3D world-to-screen projection and waypoint markers/beacons,
using existing camera/matrix readers, guarded WGC brackets and frame mapping.
Two source inventories found the reusable path; a worker is implementing a small
offline screenshot marker renderer while root obtains fresh projection evidence.
The current recorded-route version passed a final reverse replay at **0.04980
units**, all **34 pulses released**, 4,568 ms requested hold; stationary XYZ/yaw
drift were zero and desktop inspection showed no held inputs. Receipt:
`artifacts/waypoint-run-4e2adb29a285458f80183f9c8d88522f.json`;
validation `artifacts/final-replay-69312-validation.json`. App PID56956 is idle at
7/7 reverse, RIFT PID69312. Root alone coordinates live work and avoids user input.

**11:29 EST NOVEMBER 12 — FINAL PLAYBACK CONTROLS AND INTEGRATION GATE:** On
**AMD-DESKTOP**, initial Forward/Reverse availability now reflects observed endpoint,
height and directed route-length checks. Fresh backend admission is retained.
Root review fixed malformed height preview handling; the final offline gate passed
**171 tests** (153 waypoint + 18 controller/launcher). A real UI-only open-route case
enabled only Reverse at its end. The original seven-point route/cache and genuine
7/7 forward checkpoint are restored; fresh native XYZ/yaw drift were both zero.
App PID56956/window6557616 is idle, RIFT PID69312. No gameplay input was sent.
Code work is ready; final evidence/cleanup/handoff continue to the 11:56 EST goal end.

**11:19 EST NOVEMBER 12 — ENDPOINT DISTANCES VISIBLE:** On **AMD-DESKTOP**, the idle
summary shows Start/End distances in original route order and the footer explains
the 0.30-unit playback entry requirement. Twenty-three focused state tests passed,
with root review. Actual 0.16/0.03 labels matched a fresh native read, the layout
fits and genuine 7/7 progress is unchanged. App PID62852/window27203042, RIFT
PID69312; no gameplay input. Goal remains active through 11:56 EST.

**11:10 EST NOVEMBER 12 — POINT EDIT SHORTCUTS VERIFIED:** On **AMD-DESKTOP**,
F2 edits the selected name, Alt+Up/Down reorder, list Delete removes points and
Ctrl+Enter in Name/X/Z applies edits. Busy/closing guards and ordinary text editing
remain intact. Eighteen focused tests and live F2/no-op apply/reorder/Undo/Save
passed, with root review and no game input. Full route/cache are exact; genuine
7/7 forward progress restored separately after actor/epoch verification. App
PID62516/window5313042, RIFT PID69312. Goal active through 11:56 EST.

**11:01 EST NOVEMBER 12 — DEFAULT FILE REOPEN AND ZOOM VERIFIED:** On
**AMD-DESKTOP**, normal default app reopening restored the matching source filename,
Saved status and genuine 7/7 forward checkpoint. Quick Save worked without a
chooser. New +/−/Fit controls redraw the preview at 2/5/10/20 units; live zoom
spread the recorded corners and Fit restored the full view. Thirty-two combined
preview/window-state tests passed, with root review. Route/cache/checkpoint stayed
exact and no gameplay input was sent. App PID45976/window27071970 is idle; RIFT
PID69312. These checks resumed under Joey's noninterference condition. Goal active
through 11:56 EST.

**10:55 EST NOVEMBER 12 — SOURCE FILE RECOVERY IMPLEMENTED:** On **AMD-DESKTOP**,
default reopening can retain quick Save's source path only when the restored route,
snapshot and local file match. Changed/missing sources remain unbound; legacy
snapshots still load. Forty-six focused Tk tests and root/independent code review
passed. Real-window source recovery is pending: physical Escape stopped Computer
Use, and desktop checks remain paused. No subsequent UI/game input was sent. App
PID47376 is running with RR2/PID69312 title; current pose/UI were not re-observed.
Core record/replay/STOP/full-game restart had already passed live. Next: finish
preview zoom controls with offline checks while desktop interaction stays paused.

**10:47 EST NOVEMBER 12 — ROUTE EDIT UNDO WORKS:** On **AMD-DESKTOP**, Undo restores
the last 20 route edits, including full metadata/order/selection; it keeps the
current file and leaves playback progress cleared. Ctrl+Z is scoped to the point
list. Fourteen focused GUI tests and live reorder→Undo→Save passed with no game
input. The saved document again equals the original recording. Genuine 7/7 forward
progress was restored separately after unchanged-pose verification. App PID48384,
RIFT PID69312; goal active through 11:56 EST.

**10:42 EST NOVEMBER 12 — EVERYDAY FILE CONTROLS WORK:** On **AMD-DESKTOP**,
Save Route writes the current file, Save As creates a copy, and the window shows
Saved/Unsaved changes. Ctrl+S/Ctrl+Shift+S work while idle. Twenty-nine focused
tests passed; actual recovered Save, dirty edit, Save As cancellation and direct
Ctrl+S save all worked without gameplay input. The complete layout now shows the
STOP/recording help text. App PID76408 is idle at genuine 7/7 forward on the exact
original route copy `artifacts/waypoint-ready-route-69312.json`; cache, Atank pose
and basis are unchanged. RIFT PID69312. Goal remains active through 11:56 EST.

**10:35 EST NOVEMBER 12 — SELECTED WAYPOINT EDITING WORKS:** On **AMD-DESKTOP**,
select a row, edit Name/X/Z and choose Update Selected. Actual edits reset progress;
renaming preserves recording provenance/heights, while coordinate changes become
manual points. No-ops retain progress. Five focused tests passed; live no-op and
rename/Save preserved the expected full document with no game input. Original route
and genuine 7/7 forward checkpoint were restored afterward, with unchanged Atank
pose/basis. App PID60252, RIFT PID69312. Next: direct Save/Save As and visible
unsaved status. The five-hour goal remains active through 11:56 EST.

**10:26 EST NOVEMBER 12 — SEVEN-POINT RESTART/RESUME AND HALT EVIDENCE:** On
**AMD-DESKTOP**, RIFT PID19692 exited normally with the GUI-taught route at 3/7;
the same window reconnected to PID69312 with unchanged checkpoint, position and
basis. Explicit Resume visited only Recorded 4–7, ending 0.02991 units from the
endpoint with all 24 pulses released. The preceding automated STOP click caused
a foreground halt; it is recorded honestly as such. Ordinary movement halts now
retain the existing stationary measurements too, without changing their failure
reason. Twenty-four focused tests and a live zero-input distance refusal passed.
App PID47320 is idle at 7/7 forward. Joey chose everyday route controls as the
next useful work; the five-hour goal remains active through 11:56 EST.

**10:16 EST NOVEMBER 12 — SAVED ROUTE RESTORES BEFORE FIRST PLAY:** On
**AMD-DESKTOP**, default app restart now restores the last successfully loaded,
saved or recorded route even before a playback checkpoint exists. The full
seven-point document restored live with Resume disabled and no input. Explicit
routes and saved progress retain precedence; failed snapshot writes preserve the
saved file and prior snapshot. Focused state/recording checks passed (21 tests),
plus two teaching-publication tests. The exact original 7/7 reverse checkpoint
was restored afterward; Atank's pose and basis are unchanged. Current app PID47320
is idle, RIFT PID19692. The five-hour goal remains active until 11:56 EST.

**09:57 EST NOVEMBER 12 — WALK + RECORD WORKING IN THE WINDOW:** On **AMD-DESKTOP**,
one button now walks the loaded points and saves/loads their actual observed path
through the existing controller. A live loop captured 49 samples into seven points
over 14.13467 units with all 31 pulses released. GUI reverse replay completed all
seven points within 0.08405 units of the recorded start, all 33 pulses released.
The actual route and provenance are preserved as
[gui-taught-route-2026-11-12.json](validation/gui-taught-route-2026-11-12.json).
STOP/queued-publication tests preserve the prior route and progress; 22 affected
GUI tests passed after review. App PID77020 is idle at 7/7 reverse; RIFT PID19692
is on the established left display, using the unchanged basis. Goal remains active.

**09:35 EST NOVEMBER 12 — RECORDING SOURCE LOSS AND BUDGET:** On **AMD-DESKTOP**,
normal RIFT exit during capture discarded the incomplete recording and preserved
saved progress. The same app reconnected to Atank in PID19692 without restarting
capture; XYZ and the movement basis stayed unchanged. Recording now shows its
actual distance/sample budget instead of the previous playback's remaining length.
The readout matched a live 1.03-unit step; cancellation kept the saved route and
a two-pulse return finished 0.05912 units from the starting point. Ten recorder
and fifteen GUI tests passed. App PID63676 is idle at 4/4; see the
[recorded-route handoff](handoff-2026-11-12-recorded-routes.md) for source evidence.

**09:18 EST NOVEMBER 12 — CLI/WINDOW RESUME HANDOFF WORKING:** On **AMD-DESKTOP**,
the public CLI resumed a GUI checkpoint at 2/4 and finished within 0.12380 units.
Terminal Ctrl+C then stopped a new CLI run with all nine pulses released and
zero measured post-stop drift. GUI Refresh picked up its saved 2/4 cursor;
explicit GUI Resume finished within 0.06348 units. CLI failures now retain durable
run/input/checkpoint evidence, and Refresh reconciles matching saved progress.
Twenty-eight focused tests and these live cases passed. App PID71280 is idle at
4/4; the movement basis is unchanged. Exact evidence and limitations are in the
[recorded-route handoff](handoff-2026-11-12-recorded-routes.md). Goal remains active.

**08:45 EST NOVEMBER 12 — COLD START AND F8/RESUME VERIFIED:** On **AMD-DESKTOP**,
the waypoint app opened before RIFT existed, stayed waiting through character
selection, then reconnected the same app window to Atank in new PID79136 without
starting movement or changing the basis. Physical F8 stopped a forward replay
during facing at cursor 1/4; all four turn pulses released and subsequent native
poses were stationary. Explicit Resume completed the remaining three points
within **0.05712 units**, with 22 released pulses. Exact evidence and STOP latency
limits are in the [recorded-route handoff](handoff-2026-11-12-recorded-routes.md).
The five-hour goal remains active following the user's continuation instruction.
Later F8 during translation stopped after one released S pulse with zero measured
XYZ/yaw drift. Recording cancellation preserved unfinished progress, and Resume
finished within 0.17762 units. A live wrong-endpoint refusal exposed and then
qualified a GUI fix: completed checkpoint, preview and Resume now agree after
refusal. GUI actions also retain separate input receipt paths. Sixteen focused
GUI tests passed; exact receipts are in the same handoff.
Normal app closure during translation subsequently released all six pulses and
saved 1/4 progress. Reopening stayed idle; explicit Resume completed within
0.07079 units. RIFT was restored to its established left display, with a fresh
rendered capture and no held desktop inputs. App PID71916 is idle at 4/4;
reacquire its game identity before input.

**08:25 EST NOVEMBER 12 — PASSIVE RECORD/REPLAY WORKING:** On **AMD-DESKTOP**,
the updated native reader let GUI Record → Stop Recording save 732 valid samples
as four actual points with both corners, over 10.2944 units. Two samples reacquired
changing pose bytes and then passed; owner/epoch checks were retained. Direct GUI
reverse playback finished within **0.15947 units**; fixed-facing forward playback
finished within **0.28199 units**, including slower S travel under the unchanged
budgets. All 26 reverse and 17 forward pulses released. The passive route is saved
in Git, and ordinary Save Route preserved its full document. Matching-file Load
and explicit-route app restart subsequently retained an unfinished 2/4 cursor;
Resume completed within **0.18620 units**, four released W pulses. See the updated
[recorded-route handoff](handoff-2026-11-12-recorded-routes.md) for exact receipts,
qualification limits, current process state and the active goal's next work.

**NOVEMBER 12 — RECORDED ROUTES / INTERRUPTION CHECKPOINT:** On **AMD-DESKTOP**,
controller teaching retained both corners of a 9.998-unit path; forward/reverse
playback worked. GUI STOP retained reverse progress at 3/4; app restart and a full
RIFT PID31696 → PID3820 restart preserved it, and explicit Resume completed the
last leg within **0.06796 units** using the unchanged movement basis. Passive GUI
recording still needs moving-player acceptance after a tested capture-race fix.
RIFT was absent after an interrupted subsequent launch; crash cause is unknown.
The owned waiting app was closed. Joey requested handoff/commit/push and then
continuation of the active goal. Start at
[the recorded-route handoff](handoff-2026-11-12-recorded-routes.md); its route data
is preserved in Git, with local capture/receipt references and exact limitations.

**04:31 EST NOVEMBER 12 — WAYPOINT RESTART RECOVERY WORKING:** On **AMD-DESKTOP**,
the prototype now reuses the same-host/build/player numerical movement/turn seed
across process epochs, keeping original measurement provenance and freshly pinning
the live PID/start/SHA/HWND and native player owners. Reused-seed pulses must pass
direction/speed/drift feedback before another pulse. The default single-client
launcher reconnects only while idle, after the old process truly ends; explicit
PIDs remain pinned and interrupted trips do not resume themselves.

Live full exits/relaunches: **18092 → 79012 → 31696**. The final restart reconnected
the same waypoint app **PID69060**, preserving the route and coordinates. The
original movement-basis SHA stayed unchanged; no calibration routine or basis
rewrite was needed. A three-point forward-facing triangle completed **0.08265
units** from its final point, all **27 pulses released**, no target loss.
Facing restoration finished within **1.248°**, without XYZ movement. Atank is
settled at `(7424.656738, 863.585876, 2946.182129)`, bearing **−6.706013°**.
RIFT is back on the left display; game start ticks **639300720494342174**,
HWND **59246246**. Reacquire identities before new actions.

Fixed the real restart-only signed-zero orientation decode failure; nonzero bit
mismatches still reject. Added native expected-HWND validation before focus/input.
**98 focused Python tests and 75 native move-key tests pass.** Evidence:
`artifacts/waypoint-restart-8f221c26b1994205bea0375d3323b889/` and
`artifacts/waypoint-run-04b0b0e8cab74168ad7dfae2f0c8e86b.json`.
See [current use and restart behavior](workflows/physical-waypoints.md).
Same-build/player recovery is demonstrated; native candidate labels and the
20-unit/open-ground limitations remain. Concurrent work is preserved.

**03:23 EST NOVEMBER 12 — CLOSING HANDOFF:** The working physical waypoint
prototype is open and idle on **AMD-DESKTOP**, pythonw PID61684, with the tested
triangle loaded. Fresh WGC/native before/after reads agree on Atank's settled
XYZ (7424.674805, 863.586121, 2946.075439), body bearing −5.457765°; exact game
identity is unchanged and native inspection reports no held desktop inputs.
Start here: [physical waypoint handoff](handoff-2026-11-12-physical-waypoints.md).
The implementation, live results, launch commands, restart/obstacle limitations
and preserved concurrent edits are recorded there. No route starts on launch.

**02:54 EST NOVEMBER 12 — PHYSICAL WAYPOINT PROTOTYPE WORKING:** On verified
**AMD-DESKTOP**, double-click `Waypoints.cmd` to open the local physical RIFT
waypoint window. Save the current point, click the local preview or enter X/Z;
Go Selected / Run Route use the existing feedback controller. Face Selected and
Face, then walk use measured A/D rates with fresh body-facing feedback. Live pose
updates while idle; route JSON can be loaded/saved, reordered and cleared.
**Add Target** saves a fresh selected entity's fixed ground position without
input. Add Target → Face Selected aligned to the practice dummy within 0.236°,
with unchanged XYZ and the dummy centered in a fresh WGC frame; no target travel
or attack was attempted.
CLI `--run-route PATH --execute` now runs saved routes through the same controller
and retains all named legs. A one-unit outbound/return trial finished 0.00414 units
from home using three released W/S pulses, with unchanged bearing.
CLI F8 now shares the existing listener; SIGINT latches STOP without killing the
native child before key-up. A programmatic SIGINT during one real W subprocess
finished its release, dispatched no second pulse and left the player settled.
The longest GUI trial completed a **13.66-unit, three-point triangle**, returning
**0.150 units** from its start in approximately one minute: 27 released pulses,
3,700 ms requested hold, no target loss. Separate facing restored the pre-route
bearing within **0.361 degrees**, without XYZ movement. See the
[waypoint guide](workflows/physical-waypoints.md) for commands and receipts.

An earlier GUI-focus STOP really left Atank moving; Joey confirmed no manual
input. The native helper now retains release timelines, latches blur and attempts
an owned-window release-only fallback after global key-up. F8/click STOP and a
targeted mid-hold blur trial subsequently left the player stationary. The GUI
preserves game focus during STOP and waits for cleanup on close. Generic Computer
Use activation of RIFT caused a black/stale window again; the existing BlackBox
recovery restored fresh WGC frames without restarting the game. **Use native
move-key focus and WGC screenshots; keep Computer Use on the waypoint window.**

Current-epoch open-ground prototype only: 20-unit planned-route cap, bounded
pulses, exclusive input ownership, fresh exact PID/start/build/player checks;
no obstacle routing or full-game restart qualification. The basis deliberately
rejects a new process epoch. Native read-only identity checks reduced measured
per-check delay from 411 ms to 230–234 ms. Focused checks: 117 native control
tests, 33 waypoint tests, 21 frame/observation tests and 14 WGC self-checks passed;
these are scoped checks, not a full-repository gate. The physical process was
PID18092/start639300391441133615; reacquire identity before new actions. LEGION,
VMs and peer edits were left untouched. Historical notes below predate this work.

**19:25 EST NOVEMBER 11 — PHYSICAL TURN SCREENSHOT COMPARISON READY OFFLINE:** Added `scripts/physical_turn_visual_pair.py` to compare two saved WGC probe PNGs with their source-hashed JSON receipts. It refuses mismatched PID/start/executable SHA/HWND, wrong image hash/size, duplicate JSON keys, stale/reversed times and unusable/blank captures; returns sampled central-scene change fraction without claiming actor or camera yaw. **8/8 synthetic tests passed** on AMD-DESKTOP with Pillow 13.0.0. This complements the concurrent `tools/physical-wgc-probe` rather than duplicating it; an isolated overlapping C# prototype from this effort was recoverably retired. **No live capture, RIFT input or GUI lock recovery attempted.** The active desktop quarantine remains untouched. Next: once independently recovered/eligible, acquire genuine before/after physical RIFT stills and pair them with bounded A/D and native actor-pose observations.

**14:25 EST NOVEMBER 11 — C# KEY-DOWN/KEY-UP TIMING INSTRUMENTED; 3-GENERATION IMPORTER VERIFIED:** On locally verified AMD-DESKTOP, extended the existing bounded `move-key` helper (no new controller) with `keySendEvents` recording each successful/failed SendInput key-down/up call's start/return UTC and a monotonic `keyHoldWindows` min/max/midpoint estimate, including unconditional watchdog-thread release. The estimate brackets Windows insertion (not exact game consumption) and refuses missing/failed/replayed/overlapping up/down events; A/D `turnRateCandidate` now prefers this estimated hold, requiring clock consistency, instead of whole executor overhead. Updated `physical_move_key_calibration.py` to use the new midpoint when valid and to keep original and intermediate envelope-only receipts labeled by precision; real original W400 receipt replay succeeded. **49/49 focused C# tests, 28/28 Python tests, full .NET Live suite 1196/1196 passed**. Physical RIFT `move-key` preview with `--measure-actor-pose` returned `inputSent=false`. No new game input; desktop-capture quarantine still present/unmodified; other developers' files untouched. See [move-key quickstart](move-key-quickstart.md). Next: only once reviewed screenshot ownership can be established, collect one paired physical A/D movement/angle observation using exact input-time bounds and independently observed view change.

**12:04 EST NOVEMBER 11 — NATIVE ACTOR/ORIENTATION BURST THROUGHPUT BREAKTHROUGH:** On verified AMD-DESKTOP physical RIFT (PID44888 exact start/build), fixed repeated .NET executable SHA rehashing **after every sample** in the actor-pose and orientation samplers: a 30-sample burst now fully revalidates once after all owner-pinned reads, before publishing; single-sample semantics unchanged. Real actor-pose 30/0 acquisition **1,136.475 ms → 7.857 ms (25.52 → 3,690.98 Hz; 144.7×)**; total with final hash **1,182.502 → 52.762 ms**, repeated 51.084 ms. Physical orientation 30/0 **6.615 ms acquisition (~4,384 Hz)**, **43.341 ms full capture**. Fixed Python 100 ns timestamp truncation in `physical_rift.py` and `analyze_physical_turn_pair.py` after first fast orientation report was falsely rejected; original report now validates and a new fast run succeeds. **46/46 focused .NET tests and 62/62 Python tests passed**; five-sample 100 ms paced modes also passed. No game input, GUI, VM or LEGION activity. Values remain cached/heading-unqualified. See [native heading burst performance evidence](validation/physical-fast-native-heading-burst-2026-11-11.md). Separate screenshot quarantine remains untouched; current priority is independently qualifying live A/D turn delta once control/capture ownership is recovered.

**11:43 EST NOVEMBER 11 — SMOOTHED-SCALAR DIRECT-HEADING NEGATIVE CONTROL:** Verified AMD-DESKTOP physical RIFT, read-only only. Compared pinned saved scalar/actor-pose pairs near 02:08 UTC and 16:36 UTC (same PID/start/build/player/entity/components, capture gaps 6.47 and 10.10 seconds). Actor-matrix angle candidates changed **111.882333° → 10.228062° (−101.654272°)** while all four scalar raw float32 fields remained **0,0,0,15**. These fields do not show tracking of *direct absolute* heading across these separated states; they may still represent an offset/smoothing state and actor matrix remains body-yaw-unqualified. New offline comparator + tests **24/24 passed**, real hash-pinned result saved in ignored artifacts; see [scalar-vs-actor negative control](validation/physical-smoothed-scalar-actor-angle-negative-control-2026-11-11.md). Workbridge's NEW screenshot quarantine remains active with owner PID32516 and two un-attributed descendant candidates, `releaseEligible=false`: no archive, bypass, retry, or game input. Peer work untouched; next heading qualification requires safe screenshot recovery followed by paired changed-state A/D observations.

**11:29 EST NOVEMBER 11 — PHYSICAL NATIVE MATRIX COPY RECONFIRMED AT TWO ANGLES; VISUAL TEST BLOCKED:** Verified AMD-DESKTOP only. Reused existing `analyze_physical_turn_pair` validation to add an offline cross-source comparison of position secondary matrix `+0x94` with actor matrix `+0x398`. The exact-build static copy via RVA `0x687320` was already documented; **new** read-only 5+5 samples at **10.228061839°** matched all nine raw float bits, independently reproducing the prior single-sample **111.882333363°** match. Same process/build/player/position component anchored, not independent game-facing proof. **18/18 focused Python tests pass**. A fresh WinApp screenshot attempt was blocked with `DESKTOP_TREE_UNSETTLED`; exact request `rr2navposebeforeA20261111b` quarantined under lease `d85dd9f0-93e8-4e09-a8ca-ab996efb8586`, owner PID32516 still active; **no desktop cleanup, retry or game input performed**. See [two-state bitcopy validation](validation/physical-orientation-actor-bitcopy-two-states-2026-11-11.md). Next practical requirement is reviewed desktop-control recovery and contemporaneous A/D native+visual changed-state comparison; no LEGION/VMware/peer work touched.

**11:17 EST NOVEMBER 11 — SEPARATE POST-RELEASE XYZ CONSISTENCY CHECK ADDED (OFFLINE):** Verified AMD-DESKTOP. `physical_move_step_feedback.py --post-position` optionally accepts an additional native-position report sampled **after** the helper receipt, requiring same process/build/player, distinct source hash, 0–5 second gap, a burst no longer than 2 seconds with every sample stationary, and agreement with the receipt endpoint within 0.05 planar/0.10 vertical units. A matching later native candidate is used for the one revised offline controller step; contradictory, stale or moving reports block with no next step. **39/39 focused Python tests passed** including CLI and negative cases. This remains the **same native cache reader**, not independent RIFT game consumption proof or navigation authority; no new game input. See [physical prediction/feedback evidence](validation/physical-waypoint-prediction-feedback-2026-11-11.md). Peer edits untouched; next actual requirement is a fresh short pulse with matched independent visual/Lua and native position evidence.

**11:12 EST NOVEMBER 11 — FEEDBACK-DRIVEN SECOND-STEP CALCULATION WORKS OFFLINE:** Verified AMD-DESKTOP. Extended `physical_move_step_feedback.py` to replay the existing `WaypointController` state (one original pending decision, actual observed hold charged to original budget, then receipt-based candidate feedback), yielding **at most one revised offline candidate** when movement is consistent and useful. A synthetic W150 with measured 155 ms produced a bounded revised **Q** action; an equally consistent off-corridor sample produced **stop-and-review** instead. Within-tolerance observation requires separate stationary arrival confirmation; divergent or mismatched feedback produces no second step. **35/35 focused Python tests passed**; no gameplay input, no other-host/VM operations, and no peer-owned file changes. Details in [physical prediction/feedback report](validation/physical-waypoint-prediction-feedback-2026-11-11.md). Next: match a fresh physical short-pulse receipt to real pre/post native XYZ and independent visual evidence before considering any live feedback loop.

**11:04 EST NOVEMBER 11 — PHYSICAL WAYPOINT PREDICTION/FEEDBACK READY OFFLINE:** Verified AMD-DESKTOP. Existing `scripts/physical_move_basis_waypoint.py` now reports predicted X/Z displacement and endpoint for its bounded candidate action. Added read-only `scripts/physical_move_step_feedback.py`: recomputes the basis/position proposal, binds a completed helper receipt to the same command, player/process/build, and timely matching start position, then compares the scaled predicted versus observed native XYZ delta and target progress. A divergent observation returns `stop-and-review`; nothing ever issues game input or upgrades candidate data to navigable proof. **25/25 focused Python tests pass**. The original W400 receipt was correctly **blocked** against the new W100 synthetic proposal with `feedback-command-mismatch` (exit 2); no false action correlation. Full notes: [physical prediction/feedback report](validation/physical-waypoint-prediction-feedback-2026-11-11.md). No fresh input, LEGION/VMware activity or peer file changes; next real qualifying work is paired same-facing short-pulse observed movement and independent RIFT visual/Lua evidence.

**10:56 EST NOVEMBER 11 — EMPIRICAL BASIS → ONE-PULSE WAYPOINT PREVIEW WORKS (OFFLINE):** Verified AMD-DESKTOP. Added `scripts/physical_move_basis_waypoint.py` to feed the actual five-receipt physical movement model and a current-build native position report into the existing bounded `WaypointController`, with exact process/start/build/unit checks, calibration-before-position chronology and no input. Real read-only XYZ sample (3 unchanged observations) X7430.312/Y863.586/Z2966.3079 plus an explicitly synthetic nearby destination X7429.674591/Z2966.531579 yielded **candidate W100 ms**, predicted distance **0.675517→0.301138**; no movement was executed. Later S/Q/E velocities are a hypothesis rotated from old strafe data, not a measured same-heading calibration. `movementEligible=false`, `navigationEligible=false`, `arrivalQualified=false`, `gameResponseVerified=false`, `inputSent=false`. **39/39 focused Python tests pass**; no live input, cross-host, VM or peer-file changes. See [offline basis waypoint integration](validation/physical-basis-waypoint-offline-2026-11-11.md). Next actual capability gap: qualify native facing and current-heading short-pulse response before supervised physical waypoint movement.

**10:49 EST NOVEMBER 11 — FOUR-DIRECTION PHYSICAL MOVEMENT BASIS RECOVERED WITHOUT INPUT:** Verified AMD-DESKTOP. Recovered and validated the original successful W750 and S500 helper receipts alongside Q500, E500 and later W400; all use the same physical PID/start/build/player identity. `scripts/physical_move_basis.py` now computes from exact actual hold times: early W/S **179.996°** opposite at **2.004×** forward/backward speed ratio, W/Q **89.977°** perpendicular, Q/E **179.998°** opposite at **0.999960** speed ratio, and early/later W **17.435°** direction shift with **0.9990** speed ratio. The optional later-facing Q prediction uses an **unverified rigid-rotation model**, not measured later strafing. 19 historical same-owner actor-pose reports span 111.882°, 79.719°, 10.228° but lack tightly paired A/D response evidence. Importer precision issue corrected: velocities now divide by exact observed floating-point ms rather than rounded ms; previous saved JSON calibrations are superseded for precise velocity. **31/31 focused tests pass**. All outputs have `navigationEligible=false`, `sameFacingConfirmed=false`, and `gameResponseVerified=false`; no game input, legacy/VMware/LEGION operations, or other developer-file changes. See [cardinal movement basis validation](validation/physical-cardinal-movement-basis-2026-11-11.md). Next: qualify current same-facing W/Q short-pulse calibration under independent visual and native heading evidence, then move the bounded waypoint controller from offline estimates toward reviewed real feedback.

**10:36 EST NOVEMBER 11 — REAL W/Q/E HELPER RECEIPTS IMPORTED OFFLINE:** On verified AMD-DESKTOP, added `scripts/physical_move_key_calibration.py` to ingest the existing bounded C# `move-key` JSON receipt, verify reported key insertion/release, actual hold, same-player native XYZ and position/gap consistency, and export an explicitly **non-authoritative candidate** vector tied to the receipt SHA-256. Replayed genuine saved Workbridge jobs W400 (408.2 ms, X/Z per ms -0.006001716/-0.000751471), Q500 (519.9 ms, +0.001073077/+0.005919038), E500 (511.1 ms, -0.001073777/-0.005921526). Q/E cosine **-0.99999999917**, speed ratio **0.99957247**, but independent heading continuity/game consumption remain **unverified**. W was recorded later with intervening turning experiments; **do not combine W and Q as same-heading navigation basis**. 39/39 focused Python tests passed; all source/validated output JSON retained under ignored `artifacts/`. The earlier initial W output with a bad newline is retained but invalid; only `*-validated.json` outputs should be used. See [real receipt calibration evidence](validation/physical-wqe-helper-receipt-calibration-2026-11-11.md). No new input, changes to LEGION/VMware, or edits to peer-owned files. Next: qualify aligned same-heading vectors before any waypoint execution.

**10:27 EST NOVEMBER 11 — PHYSICAL CALIBRATION IMPORT MISMATCH FIXED; READ-ONLY STATIONARY NEGATIVE CONTROL:** Verified AMD-DESKTOP and current branch; no live key input or VMware/LEGION access. Real physical movement trials used 400–500 ms key holds, but offline `physical_calibration.py`/`physical_waypoint_decision.py` previously rejected all holds over 150 ms. Physical **reference calibration** now accepts explicitly supplied 20–1000 ms holds with proportional horizontal-displacement plausibility bounds. The generic movement controller's default calibration limit and all planned waypoint **action pulses remain 20–150 ms**; candidate reports retain `movementEligible=false`/`actionVerified=false`. **39/39 relevant Python tests pass**, including the physical 400/500 ms import and 150 ms output clamp. Separate real read-only actor-pose bursts (8 samples at 200 ms and 10 samples at 0 ms) returned identical actor-matrix angle **10.22806184°**, 0 positional change, same process/owner; the earlier 3-sample burst and new 8-sample burst also matched across a **1567.59 s** gap. This is a stable stationary negative control, **not qualified actor yaw or turn-rate behavior**. Retained raw reports: `artifacts/physical-native-actor-pose-28322245eb3c4c9fa8a57e9727c2ffc7.json` and `artifacts/physical-native-actor-pose-b27bfe1f3415443382e0f8cabbaf2366.json`. The previous post-A W live-input action remains unexecuted. Next: add a straightforward importer from an actual helper receipt so observed holds/XYZ need not be reconstructed, then validate signed A/D pose changes when input becomes eligible.

**NOVEMBER 11 — PHYSICAL TURN-POSE CALIBRATION SCAFFOLD; NO NEW GAME INPUT:** Verified AMD-DESKTOP only, branch `codex/modular-foundation`. Added optional `move-key --measure-actor-pose` to RR2's existing .NET 10 helper, reusing the current-build same-owner matrix reader and bracketed XYZ rather than building another controller. Before-capture must succeed before an action could be sent; after-capture never repeats input and is withheld for uncertain release/target state. Results include signed shortest actor/model planar-angle deltas, changed actor-matrix bits, capture gap and exact identity. Added a single-A/D `turnRateCandidate` using **actual measured hold milliseconds**, refusing unqualified/missing angle, input/release, or stale timing. Values remain explicitly **candidates** with `actorHeadingQualified=false`, `navigationEligible=false` and `gameResponseVerified=false`. Focused `MoveKeyCommandTests` **44/44 passed**, plus the complete .NET 10 Live test suite **1188/1188 passed**; a real `--measure-actor-pose` preview returned `inputSent=false`. **No live pulse with this option was performed**, and the previously blocked post-turn-W test was not rerouted. Prior A/D screenshot visual response is recorded in [the physical A/D validation](validation/physical-ad-turn-visual-verification-2026-11-11.md). Next: when live input is eligible, compare same-epoch pose changes against independently reviewed A/D screenshots and measured forward vectors before trusting numeric steering. Unrelated concurrent changes preserved.

**08:53 EST NOVEMBER 11 — PHYSICAL RR2 FOCUS AND BOUNDED W INPUT SUCCEEDED:** Verified `AMD-DESKTOP`; physical RIFT PID **44888**, start ticks `639299470183328173`, build SHA `1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`, HWND `0x911EC` (run-specific, not reusable). After the original RiftReader C# helper successfully focused this same window and reported one bounded W pulse, RR2's `move-key` now invokes that legacy-proven attach-first/SetForegroundWindow sequence synchronously, then rechecks exact RIFT window/identity before input. One RR2 `W` request (750 ms) from Edge foreground PID59072 returned attached foreground/target threads=true, foreground RIFT PID44888, Windows input inserted=true, release=true, observed hold **770.2 ms**, no target loss or cancellation. Same-unit candidate native XYZ: (7439.9897, 863.58545, 2967.548) before; (7435.413, 863.58545, 2968.3796) after; planar displacement **4.6516**. This is changed-state correlation, **not independent game-input consumption proof**. Focused .NET 10 `MoveKeyCommandTests` **34/34 pass**. No VMware/LEGION access, no repeated pulse, unrelated pending scripts and lockfiles preserved. Next: independent RIFT UI/Lua correlation for character movement and repeatable focus under fresh process epochs; do not label one successful run universal reliability.

**02:28 EST NOVEMBER 11 — PHYSICAL MOVEMENT/ORIENTATION READ PATH ACTIVE; NO GAME INPUT:** Independently verified local machine `AMD-DESKTOP`; physical RIFT PID **44888**, start ticks `639299470183328173`, exact SHA `1935A05C...` at the observations (not reusable pins). Previous milestone `63d9e0a` added native burst X/Z displacement/path metrics, offline named-anchor progress and before/after turn-candidate comparisons, plus exact bound PID/start validation for the C# control identity endpoint. Milestone `a5fd0bf` added a single read-only `physical_rift.py` command that captures current native XYZ and previews distance to a saved anchor; a 5-sample physical capture against an explicitly synthetic +5 X anchor completed with distance 5.000, path 0.000 and no input. The Python host now has an explicit physical-only `native-xyz`/`native-orientation` candidate route with PID/start/SHA and local-host checks, preserving VMware paths; both gateway method calls succeeded against the physical client using the current native reader (the authenticated socket/daemon lifecycle is **not** live-qualified). Focused checks: 67 Python for the first milestone, 46 for the one-command CLI, 27 host-route Python and 29 C# (overlap between suites; not full-repository validation). All values remain candidates; stationary pose does **not** qualify body heading or telemetry freshness. **Next:** validate physical host-local authentication and reader pacing read-only, then coordinate one independently reviewed physical turn/XYZ changed-state experiment with exclusive control and STOP/key release. Do not use retired VMware labs or cross to LEGION. Unrelated stats/pose/lockfile changes preserved.

**16:37 EST NOVEMBER 10 — LAB2 READER LAUNCH BLOCKER RESOLVED WITHOUT GUARD CHANGE:** On verified AMD-DESKTOP, the first `launch_live_reader.py` attempt had refused before creating a reader: saved guest preflight `artifacts/rr2-reader-lab2-20261110-1626-d7/preflight.json` showed `otherLiveProcessCount=1`, `inputSent=false`, reason `live-reader-or-unknown-command-already-running`. Source inspection confirmed this is the intentional live guest-process exclusion, not a stale queue record. A later fresh, VM-specific cached-credential guest inventory returned only PID **5940**, the exact managed control agent at `agent-28b6aea0cbfd`, readable command line classified `control-agent`; the earlier additional/unknown process was absent, and its former identity/cause were not established. Retried through the unchanged guarded launcher with a new output directory: **SUCCESS**, `reader-running-postflight-verified`, Lab2 reader PID **3412**, new nonce `8b287867d3b54ebe9a3d0bce474f27ef`, reader SHA `28B6AEA0CBFD33B8266501F46E2A62490E4634306719250BB898C9D7A0AEF01E`, game PID **7956**/SHA `1935A05C...` unchanged, receiver PID **56464**, exact VM identity stable. Reader expires automatically **21:51:25Z**; artifact `artifacts/rr2-reader-lab2-20261110-1636-d7/`. No competing reader was stopped, no controller replaced, no input sent, and no safety checks modified. **Next:** screenshot-reviewed in-game Lua `/rr2guide bind lab2 <current nonce>` only if still active and eligible, prove advancing nonce-scoped feedback, then a separately reviewed short A-turn with tightly paired native pose. A reader startup receipt alone is not an addon binding or movement qualification.

**16:23 EST NOVEMBER 10 — LAB2 POST-FIX AGENT LIVE, NO TURN INPUT THIS BLOCK:** Verified AMD-DESKTOP and the `codex/modular-foundation` checkout. Both existing managed lab owners admitted and native position/actor-pose/scalar reads succeeded (Lab1 game PID 10212, Lab2 7956 at observation; these are not reusable pins); current screenshots were acquired under verified capture cleanup. Three narrow calibration false-accept fixes were committed/pushed: stationary X/Z facing controls `1d6ceed`, adjacent turn samples `618a6ac`, and bounded movement receipt clock `5c9ebb5`. Combined focused integration: Python **94/94**, .NET 10 CLI **16/16** passed (not a full suite). Published SHA-pinned .NET Live release `28B6AEA0CBFD33B8266501F46E2A62490E4634306719250BB898C9D7A0AEF01E` (118,081,376 bytes); managed Lab2 stage and update both succeeded, guest release `agent-28b6aea0cbfd`, new agent PID 5940. Update postflight showed ready/disarmed/idle, zero held keys, no recovery; new agent returned native XYZ and actor-pose on unchanged game PID 7956, actor angle candidate 72.072°. **No new A/D/W gameplay input or heading qualification this continuation.** Next: reacquire fresh addon/reader feedback and exact ownership/review, one measured 100 ms Lab2 A pulse with tightly paired native before/after plus screenshot, then Lab1 independent D/camera-only control. Preserve eight unrelated dirty peer files and all current guards.

**15:40 EST NOVEMBER 10 — TWO-LAB FACING PROTOTYPE HANDOFF:** Current-build Lab 2 A pulse correlated with a -12.781° actor-matrix change and zero X/Z displacement, but measured hold was only 51.75 ms versus requested 100 ms; input timing failed and the baseline was not tightly paired, so facing remains provisional. Two newly committed fixes address bounded single-key insertion slack (`1c276c2`) and nonadjacent evidence replay (`5bf45c1`); guest deployment/live qualification remain unverified. Both labs previously returned fresh native telemetry, but new runs must reacquire exact process, controller, agent and lease identity. Next: deploy/verify the timing fix through the managed update path, complete a fresh reviewed Lab 2 A turn with tight before/after captures, and use Lab 1 for independent D/camera controls. No new game input this handoff. See [two-lab facing prototype handoff](handoff-2026-11-10-1540-live-facing-prototype.md). Unrelated peer files untouched.

**12:23 EST NOVEMBER 9 — CONTROLLER LIFECYCLE DIAGNOSIS CORRECTED:** Recent generation stop markers explicitly request reviewed console handoffs (`7bde2467...` at 16:49:36Z; `b20a63cf...` at 17:02:18Z), followed by clean exit receipts; these two shutdowns were requested, not unexplained crashes. This does not establish the cause of every earlier transient identity error. Fixed zero-live-records being reported as `managed-live-generation-not-unique`: it now reports `managed-live-generation-absent`; duplicate records, exiting generations and uncertain process identity remain distinct. Typed lifecycle reasons survive controller/native/inspection error reporting; no automatic retry, replacement, lease clearing or admission relaxation was added. Focused resolver/dependency/inspection/guest/native tests **168/168 pass**, plus **33/33 control-client checks** (201 total; not a full-repository run). At 17:22:40Z a current native player read succeeded in 7.26s through unchanged controller PID65300/generation `c8a58e0b71a04ff98ada672a221f07b1`, returning XYZ 6989.1533/845.0973/3285.1726, HP10635/10635, energy100/100, mana unavailable. Postflight ready/disarmed/no keys. Evidence: `artifacts/rr2-c07-native-validation.json`. Final 12:25:56 EST check correctly returned `managed-live-generation-absent`, Lab2 blocked/unheld/no pending requests. The exact prior generation now has stop marker `reviewed-lab2-vmware-console-handoff-20261109-j66` and an exit receipt at 17:23:17Z; this continuation did not request that handoff. Do not launch a competing controller during it. No controller restart or gameplay input by this continuation. W calibration remains unexecuted; do not reuse old review/reader pins.

**12:09 EST NOVEMBER 9 — CONTROLLER VERIFIED RECOVERED; TARGET VALUES EXPOSED:** AMD-DESKTOP verified. At 11:56 the prior ownership blocker had already cleared: one exact managed Lab2 controller PID65128/generation `b20a63cf8c664355a8e4dba486857515`, matching scheduled-task owner, ready/disarmed/no keys, queue unblocked/unheld and no pending requests. No replacement was started by this continuation. A 12:10 probe returned `managed-process-identity-uncertain`; read-only follow-up found a changed controller generation. At 12:12 strict ownership verification succeeded for PID65300/generation `c8a58e0b71a04ff98ada672a221f07b1`: ready/connected/disarmed/no keys/recovery=false, game PID10876 unchanged. The intermittent ownership warning is not root-cause-resolved. Added a `target` value view to the existing native selected-target sampler: lossless unit IDs, health/resources, level/combat/position candidates, source timestamps and explicit unavailable reasons; original reports/hashes and existing summary fields remain unchanged. **16/16 focused tests pass.** The updated command completed a real Lab2 read at 17:07:26Z: `raw-getter-zero-candidate`, all target values null; this is not independent proof of UI target absence. Positive target cases are offline-tested only. Evidence: `artifacts/native-selected-target-20261107/runs/lab2/1f5e30d6e3a74cbca1c3031776e1b168/`. A separate current native player read at 17:08:56Z returned XYZ 6989.1533/845.0973/3285.1726, HP10635/10635, energy100/100, mana unavailable (`artifacts/rr2-c06-native-confirmation.json`). A full-frame/detail preview rehearsal still did not establish readable movement review. No arming, gameplay input, Lua reader launch or host quarantine change. Keep native retrieval usable; W calibration remains unexecuted.

**11:51 EST NOVEMBER 9 — SELECTIVE NATIVE READS, NO NEW MOVEMENT TRIAL:** `read_native_telemetry.py` now accepts `--fields position` or `--fields vitals`, invokes only requested readers, retains default combined output, validates each source and postflight identity, and preserves safe dependency error codes without retries. Focused CLI/native tests **58/58 pass**. Live checks: **5 successful reads / 6 attempts**; both selective modes and combined mode returned the same candidate owner/XYZ/vitals. Timings varied **4.16–9.60s**; no speedup claimed. The sixth request returned `native-read-unavailable`; subsequent read-only inspection found `managed-live-generation-exiting` and a blocked/unheld Lab2 resource with no pending requests. That follow-up is not proof of the earlier failure's exact cause; no competing recovery was started. Final **11:52 EST** read-only check: status endpoint unavailable, resolver `managed-live-generation-not-unique`; Lab2 blocked/unheld, no cleanup receipt and no pending requests (519 queue rows inspected). Do not claim ready or that multiple processes are proven alive from that resolver refusal alone. Evidence: `artifacts/rr2-selective-native-c05/read-1.json` through `read-5.json`, plus `final-state.json`. Two no-input full-frame transfer experiments did not establish a readable and timely movement review; experimental AVIF decoded in about 27s but small UI text remained insufficient. No readers relaunched, no arm/gameplay commands, no host quarantine changes. Preserve peer commits and the untracked energy script. Next: retain this useful native retrieval path; movement still needs a readable full-frame review plus critical UI detail inside the unchanged deadline.

**11:31 EST NOVEMBER 9 — COMPACT PREVIEW + LOCAL STALE-ARM REJECTION; W STILL UNEXECUTED:** AMD-DESKTOP verified. Added explicit `quick_review_capture.py --compact` WebP transport (4,500-byte cap, original/preview SHA256, bounded source-coordinate crop), preserving default JPEG and all review deadlines. Tiny chat-entry previews allowed reviewed open-chat and `/rr2guide rebind` to complete; independent receiver confirmed fresh-scoped XYZ/HP under nonce `30daaf1c53be42e5a93d28304a33ed72`. The full-frame W calibration approval still arrived after its 45-second capture window. Before the new local guard, `/api/arm` timed out at the guest's 8-second deadline and the connection dropped; **no movement action was requested**. Timeout cause remains unconfirmed, not proven to be stale capture. The guest reconnected; explicit STOP succeeded and independent postflight proved idle/disarmed/no held keys, Lab2 queue unblocked/unheld with no pending requests. `control_client._arm` now rejects invalid/future/expired capture timing **before network I/O or arm-file creation**; replay of the actual expired trial capture produced `stale-capture`, zero requests, no arm file. Focused preview/client/movement checks **99/99 pass**; diff check clean. Own bounded reader PID2456 was stopped with exact PID/start/path/SHA checks at 16:31:02Z, preserving game PID10876 and control-agent PID8148. Reader pins and all c04 reviews are now historical. Evidence: `artifacts/rr2-{reader,rebind-fast,w-calibration,w-calibration-run}-20261109-c04/`. The host desktop capture lock belongs to earlier request `rr2-review-chatopen-c03`, quarantined `DESKTOP_TREE_UNSETTLED` under running Workbridge PID33712; left untouched. Remaining blocker: reliably deliver a readable **full** review image within 45 seconds; detail-only rebind success is not movement qualification. Do not relaunch readers or repeat W preparations until that route is ready. Preserve concurrent changes and the untracked energy script.

**10:56 EST NOVEMBER 9 — ONE-COMMAND NATIVE POSITION + VITALS:** Added `scripts/read_native_telemetry.py --lab lab2 --expected-host AMD-DESKTOP`, reusing managed dependency recovery and the existing native readers. It returns separate timestamped/source-hashed XYZ and vitals candidates, rejects mixed VM/game/agent/unit identities, preserves unavailable values, and serializes unit keys losslessly. No Lua binding, screenshot or game input is used; sequential reads are explicitly non-atomic and are NOT movement feedback. Focused CLI/native tests **46/46 pass**. Three live reads succeeded in **5.53s, 6.22s, 3.44s**; the last was after stopping this turn's unused, exact-epoch Lua reader PID 7364. Latest XYZ **6989.1533, 845.0973, 3285.1726**, HP **10635/10635**, energy **100/100**, mana unavailable; unchanged-state candidates only. Evidence: `artifacts/rr2-native-bundle-20261109-c03/` and `artifacts/rr2-reader-20261109-c03/owned-reader-cleanup.json`. W calibration was NOT executed: host saved-preview capture returned `UI_TURN_BUSY`, and direct-image review expired the existing console capture window. No gate was relaxed, no lock was cleared, and the stale attempt sent no input. The temporary viewer was closed. Game PID 10876/start/build and control agent PID 8148 were preserved; managed Lab2 controller recovered through existing helpers. Next movement trial still requires a working timely image-review delivery path and a newly bound source, not these native candidates.

**10:30 EST NOVEMBER 9 — REGISTRATION DIAGNOSTICS TESTED; NATIVE READOUT WORKS AFTER LUA READER EXPIRY:** Fresh host identity is AMD-DESKTOP. Finished the pending RR2 slash-registration diagnostics: success/failure is visible, a failed command does not suppress the other registration, and binding/producer behavior is preserved. Focused guidance + RR2 reference tests **35/35 pass**, including invalid-list, thrown-registration and insertion-failure cases. The earlier Say-chat incident does **not** establish registration failure as its root cause; successful input delivery is not addon acceptance. The diagnostics deployed earlier were visibly registered after `/reloadui`, and the subsequent initial bind produced fresh-scoped XYZ/HP; the newest Lua source differs from that deployed version only in its evidence-label comment. Reader PID 11660 terminated at **15:23:42Z**; its nonce/source pins are expired. The 10:11 turn was prepared only and has expired; do not execute it. The separate 09:34 trial already proved **117.6375ms** A-key hold/release, not heading. At **15:29:46Z**, the existing managed native workflow independently returned HP **10635/10635**, energy **100/100**, mana unavailable; numeric values remain **calculated candidates**, not qualified semantics/freshness/restart guarantees. Capture/cleanup verified, no new gameplay input. The portrait crop of that exact capture (source SHA256 `6DDB6F19DE858EBEE7E5034D8D81C8BEE5A60AB65B173FDC8D41070313F01D21`) was visually reviewed and matches HP 10635/10635 and resource 100/100; this is one unchanged-state sample, not changed-state qualification. Evidence: `artifacts/e2e-latency-20261106/rr2-native-check-20261109-next01/`. Full queue pagination inspected 513 records: no pending work; Lab2 ready/disarmed/no keys/unblocked/unheld, Lab1 blocked/unheld unchanged. Preserve the unrelated energy script and concurrent navigation work. Next functional trial remains a fresh-reader, screenshot-reviewed 1D W calibration, not another repeat of the completed A-key qualification.

**09:35 EST NOVEMBER 9 — CORRECTED LAB2 100MS A-TURN LIVE-QUALIFIED:** AMD-DESKTOP verified. The first reviewed reader rebind was delivered, but RIFT itself replied `Bind a reader before rebinding`; a separately screenshot-reviewed `/rr2guide bind lab2` then established the exact reader nonce, fresh-scoped XYZ and HP 10635/10635. The first turn preparation expired its 30-second queue lease before execution, with **no input**; after clean watchdog/owned-controller recovery a new fresh screenshot-reviewed **100ms A-key** trial **succeeded**. Guest `keyDownInserted` at 52.2634ms and `keyUpInserted` at 169.9009ms prove **117.6375ms** held (inside 100±25ms); release=true, stateUncertain=false. Independent addon sequence 5528→5534 and receiver sequence 1781→1784 advanced; XYZ stayed constant, so heading is **not** claimed. Independent postflight: Lab2 host ready, guest disarmed/idle/no keys, queue unblocked/unheld; Lab1 resource still blocked/unheld, unchanged. Reader PID 6500/nonce `75fa4a7b0e934c9e82cfbacb9a38b77e` expired 14:36:21Z; do not reuse. Existing `scripts/hold_review_lease.py` can heartbeat during future reviewed preparation without expanding absolute deadline or screenshot TTL. [Live validation](validation/lab2-100ms-turn-live-2026-11-09.md). Next: fresh reader, correct bind/rebind choice, 1D W calibration with independent XYZ displacement. Untracked energy script preserved.

**07:44 EST NOVEMBER 9 — NEW TIMING-FIX AGENT LIVE ON LAB2; TURN RETEST STILL PENDING:** Confirmed the executing Workbridge connector is **AMD-DESKTOP** and published the corrected native single-file agent, SHA256 `5AC4569580282DDB97BA2A9DCB08AEC2B626FCF97C4EDD04DBA08E5EC18998A3` (118,028,128 bytes). New `scripts/stage_managed_guest_release.py` staged it over authenticated cached VMware guest credentials as immutable `agent-5ac456958028`, verified the copied bytes/hash on RIFT-LAB-2, and used the existing managed updater for activation. New guest agent instance `83d1772125fa40c596da50b4390fed0f` is connected; game PID 10876/build unchanged. Screenshot-reviewed chat opening and exact `/rr2guide rebind` to fresh reader nonce `4fe8138220a74d479b0c832bee17225e` succeeded, and independent receiver output confirmed fresh bound XYZ and HP 10635/10635. Fixed the controller task's base-Python `pythonw.exe` selection and verified a real controller stop/restart/reuse. One new 100ms A-turn **prepare** returned a valid SHA-pinned review capture/plan; the short 45s review and the reader lease expired before approval, so **no turn input was authorized or executed by that attempt**. At 07:44 EST verified the host ready/connected, guest disarmed/idle, **zero keys held**, recovery=false. The new executable is live, but **100ms native hold timing is not yet live-qualified**. Lab1's blocked resource and unrelated `scripts/project_current_native_energy_variants.py` were not touched. Receipts: `artifacts/resume-rr2-{stage-20261109-0724,agent-update-20261109-0725,reader-after-hold-20261109-0726,rebind-fast2-20261109-0738,holdfix-turn-20261109-0741}`. Next: create a fresh reader/source pin and immediately complete a newly reviewed single pulse within its lease; measure guest down/up and STOP against the 100ms request.

**07:11 EST NOVEMBER 9 — LAB2 LIVE 100MS TURN PROBED; RELEASE-TIMING FIX OFFLINE-VERIFIED (NOT YET DEPLOYED):** Verified AMD-DESKTOP connector; added single-call SHA-pinned `prepare --quick-preview` and an exact screenshot-reviewed managed Lab2 click helper (commits `aac9a46`, `fe85884`, pushed). Lab2 was dead: a reviewed click on the free Respawn button returned the character alive; no purchase was touched. New game-bound reader/rebind and matching fresh XYZ/HP telemetry were verified. One separately screenshot-reviewed **100ms A turn** actually held **50.3ms** and correctly failed timing acceptance. STOP and release were verified; postflight Lab2 was ready/disarmed/idle, no held keys, recovery=false, navigation queue released. Root cause: watchdog measured from before the native down send (~50ms overhead). `BoundedControlReleaseScope` now measures hold from successful insertion while preserving its pre-send deadline admission and a separate absolute emergency cap. A delayed-insertion regression passes. **Application 392/392, Live 1,018/1,018, Python preview/click 8/8; `git diff --check` clean.** Controller helper now selects base Python `pythonw.exe` even when invoked from `.venv`, avoiding registered-task interpreter mismatch. **Live agent remains old SHA `D7A68BC6...` and the new timing fix is offline-only until republished, managed-deployed, and retested.** The latest reader nonce/source pin has expired; do not reuse. Preserve Lab1 and unrelated untracked `scripts/project_current_native_energy_variants.py`.

**06:18 EST NOVEMBER 9 — TARGET WORKFLOWS IMPLEMENTED; LAB2 BENCHMARKED:** Explicit AMD-DESKTOP target checks now route both VMware labs through lab-bound identity/task/queue/capture proofs; physical capture stays a separate adapter. Lab1 implementation has offline coverage but its live dependency admission remains blocked by changed managed runtime and disconnected guest; no cleanup/lock bypass. Lab2 completed **12/12 captures**, with 9 measured runs: legacy capture-only median **4.803s**, new capture-only **4.639s**, legacy native+UI **6.598s**. Equal-work speedup is not established; omitting native diagnostics saved **29.7%** in this sample. Physical RIFT is absent. Focused Python **269/269**, helper-manager PowerShell mocks pass. See [workflow](workflows/target-observation.md) and [benchmark](validation/observation-workflow-benchmark-2026-11-09.md). No gameplay input or VM/game restart. Next: safely recover Lab1's existing controller/guest, then qualify its capture; physical positive test needs a running physical RIFT instance.

**03:26 EST NOVEMBER 9 — LAB2 SCREENSHOT/REBIND BLOCKER RESOLVED; LIVE WATCHDOG TIMING STILL UNQUALIFIED:** On independently verified **AMD-DESKTOP**, recovered readable Lab2 screenshots and found RIFT chat entry closed. Screenshot-reviewed Enter opened it; separately reviewed `/rr2guide rebind lab2 66828c26c0a64a868a2e8e82648301ad` completed with verified delivery/release, unchanged RIFT PID 10876/build. Fresh reader PID **6032** (published SHA `D7A68BC6F88437BF08CE5629866A10D4D709FE41AA5484A2A61B55D252CE4D4C`) expires **08:27:05Z**. Receiver independently confirmed matching nonce, advancing outer sequences 222→224, addon sequences 77683→77687, fast bound-scoped/fresh-scoped XYZ `(7094.660, 821.980, 3474.800)` and HP 10635/10635. Evidence: `artifacts/resume-rr2-{chatstep-20261109-0810,rebind2-20261109-0812,reader-20261109-0811}`, source pin `artifacts/resume-rr2-source-pin-20261109-0818.json`. New `scripts/quick_review_capture.py` previews SHA-pinned BMPs as small JPEGs with original admission evidence untouched; real Lab2 smoke and focused **4/4** tests pass.

**03:26 EST NOVEMBER 9 — NO NEW MOVEMENT/TURN INPUT:** First prepared turn capture expired during slow image transfer; second reviewed **100ms A** stationary-turn attempt was refused by `/api/arm` (**HTTP 409 stale review**) before input. Both leases expired/cleaned up. Verified Lab2 at 08:26:03Z **ready/disarmed/idle, zero held keys, recovery=false, queue unblocked/unheld**. Never reuse expired reader/nonce/pin/lease/review. Next: immediate capture→fast preview→review→arm inside existing 45s window, then one guarded short timing trial with independent feedback and release evidence. The earlier 150ms→1850.3ms S hold remains unqualified under the newly deployed watchdog. Preserve Lab1 and unrelated untracked energy script.

**01:02 EST NOVEMBER 9 — FIRST LAB2 XYZ MOTION; 150MS HOLD OVERSHOT (LIVE REQUALIFICATION BLOCKED):** One authorized S pulse requested 150ms but actually held 1,850.3ms (guest down 05:33:25.763Z/up 05:33:27.613Z), rejected by the guarded runner. Independent scoped reader XYZ changed X +4.56 / Z +3.55 (~5.78 horizontal units), so input affected movement; it was NOT safe calibration or waypoint arrival. Postflight Lab2 guest disarmed/idle/no keys held, host queue unblocked, Lab1 unchanged. Exact receipts: `artifacts/sunday-night-20261108-2250/lab2-calibration-run-05/`; summary `docs/validation/lab2-first-motion-2026-11-09.md`.

Offline release-timing fix implemented: independent dedicated deadline watchdog serializes down/move/up, pinned native process/window checks avoid costly full inspection while held, STOP wakes release worker. Focused `.NET 10` tests **126/126 pass** (29 Application, 97 Live), plus native single-file smoke. This exact build has been deployed to Lab2, but remains **live-unqualified**; no movement input until fresh visual review and scoped feedback.

**01:19 EST NOVEMBER 9 — WATCHDOG AGENT DEPLOYED TO LAB2, LIVE REQUALIFICATION PAUSED:** Published SHA256 `D7A68BC6F88437BF08CE5629866A10D4D709FE41AA5484A2A61B55D252CE4D4C` (118,028,128 bytes), staged under immutable release `agent-d7a68bc6f884` and activated via managed update at 06:04:52Z. Verified new agent PID 1464 / instance `44fdcf1f522d46038bf88a90757e5b32`, native-read-lease v1, RIFT PID 10876 unchanged, guest disarmed/idle/no held keys. New reader PID 6172 / nonce `4c3d2eed6b8648e1881663013336228b` expires 06:23:28Z. The prepared rebind screenshot was obscured, so **no command was executed and no new movement pulse sent**. Lab2 controller was cleanly stopped for console handoff and restarted; postflight host connected/ready, supervisor running, guest idle/disarmed/no held keys, queue unblocked/unheld. Lab1 unchanged. Deployment receipts under `artifacts/sunday-night-20261108-2250/{agent-stage-b1acff4fe0b044fb811b9f586383f32d,lab2-agent-update-watchdog-01,lab2-reader-watchdog-01,lab2-rebind-watchdog-02}`. Next: obtain usable reviewed game capture, fresh reader/source pin, then one bounded timing trial.

**23:38 EST NOVEMBER 8 — KEY-RELEASE AGENT DEPLOYED; LAB1 MEMORY BLOCKER (NO MOVEMENT):** Offline named-anchor route progression is pushed at `c314a98`/`fa36daa`; calibration drift now fails closed at `34f0a03`, with the integrated focused suite **49/49 passing**. This is offline route planning, not a new live arrival.

Lab1's compiled early-key-release candidate `E52942D16B21F2CAF742416C80213CEADF021F1EDB98AABE4F064D1AC832AA12` is now the launcher's active/startup release `agent-e52942d16b21`. The first update returned a readiness timeout; its old agent clean shutdown and eventual completion were inspected before a second managed update. `artifacts/sunday-night-20261108-2250/agent-update-02/` records success, changed guest instance, authenticated ready/disarmed/idle/no-held-keys postflight, and native-read-lease version 1. Current agent PID 7120/start ticks `639297951237033797`; RIFT PID 8508/start ticks `639297512849368370` and build remain unchanged. No movement pulse was sent.

Live continuation is blocked by severe Lab1 memory pressure: VMX `memsize="4096"`, guest total 4,193,044 KiB/free 129,184 KiB; RIFT private bytes 5,173,563,392, controller working set only 311,296 bytes. Host had 31.49 GiB free. The status sent 04:28:36.643Z timed out after 8 s; its guest receipt was not created until 04:29:49.181Z. These observations strongly support paging/contention, but do not isolate every delay to one phase. Evidence: `artifacts/sunday-night-20261108-2250/reader02-latency-diagnostic/diagnostic.json` and the existing Lab1 host journal. Reader02 setup overlapped the outage; the timeout began before its process started.

The owned read-only reader PID 11840/start ticks `639297953351738244` was explicitly stopped and its exit verified (`reader02-stop-02/result.json`); the earlier reader expired normally. Do not reuse either source pin. The attempted console handoff stopped before creating a shutdown request because the controller was not ready; no second rebind or movement occurred. After scanner exit, fresh 04:38:47Z status independently verified the same agent connected/ready/disarmed/idle, no held keys, recovery=false, host connection 7. Recheck health before the next operation. Lab2 was not changed. Next: obtain Joey's approval for a graceful Lab1/RIFT shutdown and RAM increase from 4 to 12 GiB, then reacquire all process/session pins and resume one short calibration. No RAM, VM/game lifecycle, queue reset, or freshness relaxation has been performed.

**17:22 EST NOVEMBER 8 — CONSOLE RESERVATION DIAGNOSIS (READ-ONLY):** Workbridge identity confirmed `AMD-DESKTOP`. Both authenticated managed controller generations were independently verified connected, coordination `ready`, `consoleReservation.held=true`/`required=true`/`inFlight=0`, guest `armed=false`, `busy=false`, zero `desktopInputsDown`, and `recoveryRequired=false`. Full pagination of the existing navigation queue scanned **461 requests in five pages**, with **zero active/pending requests**, both resources unblocked and no holder. Momentary direct `ControlMutex` probes returned `controller-busy` for both labs **because the healthy managed hosts intentionally own the exclusive mutex**, not evidence of a foreign or hung console owner. Do not bypass their reservations or start another controller. The next addon-console action requires the established verified idle/no-holder, generation-specific `stop.request`/clean-exit/mutex-release handoff and subsequent managed-host restoration; only do it when a fresh reader and screenshot-reviewed command are ready. No shutdown, VM/game input, rebind, reload, or process restart occurred in this diagnosis. The separate offline receipt-to-anchor importer and focused 41/41 tests are committed/pushed at `7843754`.

**16:38 EST NOVEMBER 8 — NAVIGATION CONTINUATION HANDOFF:** Compact [Markdown](handoff-2026-11-08-1638-navigation-continuation.md) and [JSON](handoff-2026-11-08-1638-navigation-continuation.json) preserve the proven earlier waypoints, later failed-closed attempts, occupied console mutex, test boundary, and next action. At handoff, both managed lab controllers were disarmed/idle and the shared queue unheld; no new game input.

**15:38 EST NOVEMBER 8 — PYTHON TEST-SUITE BOUNDARY:**
The focused `tests.test_addon_command_console`, `tests.test_run_movement_session`, and `tests.test_hold_review_lease` modules passed **134/134** in the repo's Python 3.14 virtual environment. The entire `unittest discover -s tests` run did **not** complete within 150 seconds; a bounded 50-second verbose attempt confirmed many modules progressing but at least two import errors (`test_addon_reference`, `test_guidance_addon`) because `lupa.lua51` is not installed in either `.venv` or system Python 3.14. Do not interpret the whole suite as green; isolated environment/dependency repair and later complete test run remain follow-ups. No dependency installs or game input performed by these tests.

**15:33 EST NOVEMBER 8 — LAB1 READER RELAUNCH VERIFIED; CONSOLE MUTEX OCCUPIED (NO GAME INPUT):**
Reconfirmed the executing machine is `AMD-DESKTOP`; both managed Lab1/Lab2 controller endpoints were independently verified healthy, idle, disarmed, with no desktop inputs down and no recovery flag. Shared navigation queue had no resource holders or granted/running requests. Relaunched the pinned quarter-renewal reader for Lab1 against exact unchanged game PID 8508/start-ticks/hash: reader PID 2444, nonce `c49f891d82014ea784ae26672b3a4795`, source SHA256 `048D6DF64377374BD39B05966A87CF933F7FD5C3CD6F19D5C96CD640B0B0912A`, receiver PID 54912, verified postflight; scheduled auto-expiry `2026-11-08T20:39:57.579Z`. Two fresh `addon_command_console prepare --ui-step open-chat` attempts independently refused with `controller-busy` (nonblocking shared Windows `ControlMutex`). Did not bypass the other console owner, collect a review capture, bind the new nonce, or send any game input. Repeat live work only after the owner releases the mutex; generate all fresh review/source pins and check reader/game identities again.

**15:26 EST NOVEMBER 8 — EXPIRED-LEASE CLEANUP ERROR PRESERVATION (OFFLINE):**
`execute_armed_session` now retains the original expired-lease failure if a subsequent queue finish also rejects the already-expired request, while still requiring STOP/released-state verification. STOP failure takes precedence over queue finish rejection; finish rejection following an otherwise successful run remains a hard error. Three targeted regressions added; combined movement-session/review-lease tests **53/53** pass with `git diff --check` clean. This corrects diagnostics and failure cleanup only; it does not grant a lease, bypass any freshness gate, or demonstrate new live movement.

**15:23 EST NOVEMBER 8 — GUARDED REVIEW-LEASE HELPER DIRECT-ENTRYPOINT FIX (NO MOVEMENT):**
Two Lab1 150ms S-key calibration preparations stopped safely before arming: each queue lease expired while awaiting reviewed input. The heartbeat-only `scripts/hold_review_lease.py` helper initially failed direct invocation with `ModuleNotFoundError: No module named 'scripts'`; its direct-entrypoint import path is now fixed. Direct `--help` succeeds and six focused tests pass, including a new subprocess regression. The live heartbeat path has not yet been retested.
Both aborted trial receipts report `armed=false`, `busy=false`, `desktopInputsDown=[]`, `recoveryRequired=false`; no movement pulse was sent. Next trial must start the heartbeat-only helper immediately after prepare, review the screenshot promptly, and remain inside the original absolute queue deadline. Do not extend that deadline or relax action-ready gates. The expired-lease cleanup double-traceback also remains an ergonomic follow-up.

**15:12 EST NOVEMBER 8 — LAB1 QUARTER-AGE ANCHOR RENEWAL LIVE TRIAL (NO MOVEMENT):**
Experimental full-scan renewal now starts at 2.5 seconds of the unchanged 10-second anchor age (previously 5 seconds); strict 6,250 ms remaining-age and all input/freshness gates are unchanged. The focused .NET 10 Live/Core suites passed **1,391/1,391**, native smoke passed, and the pinned single-file reader SHA256 is `048D6DF64377374BD39B05966A87CF933F7FD5C3CD6F19D5C96CD640B0B0912A`.
After the prior addon nonce refused a new reader (`Already bound; reload the UI`), the reviewed `/reloadui` cleared it. Reload reopened LuaPadModern and RR2 Casting, both hidden through separately screenshot-reviewed controls. Final Lab1 reader PID 1172, nonce `de88e7a2580a499589478b2ba8ca43f8`, bound to game PID 8508 on SHA256 `1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`. Receiver verified advancing `fresh-scoped` XYZ and HP; no movement was sent.
The 80-second read-only sample at `artifacts/nav-quarter-renewal-20261108-02/live-freshness-sample.json` contains **81 unique envelopes**, 58 `fresh-scoped`, 22 meeting the unchanged strict action-ready budget (**27.2%**). Median scoped scan was ~255 ms; median full scan ~6,538 ms. This is evidence the experimental build operates live, **not** a matched-baseline proof that quarter-age renewal improves readiness over half-age renewal.
The registered Lab1 controller task was restarted under its existing ownership (a re-registration attempt refused the changed registration); `ensure_existing('lab1')` verified disarmed, not busy, zero desktop inputs down, exact VM/game identity. Final reader expires automatically at 20:20:35Z. Next: collect a matched baseline or a controlled bounded waypoint only with fresh strict action-ready evidence; retain the two unrelated untracked scripts.

**09:45 EST NOVEMBER 8 — TWO-LAB ASYNC FULL-SCAN DELIVERY-CADENCE MILESTONE (NO MOVEMENT):**
The pinned single-file .NET 10 async reader `ADBA0EC7047AB056934D52ADFB3F70E657C5C0D251F67A92EF756F413D8646AF` (118,019,936 bytes) runs exactly one background full scan while its single main writer continues scoped or explicitly unavailable receipts. .NET Live **992/992** and Core **380/380** passed. Both VMs' exact game/build/session admission and screenshot-reviewed `/rr2guide rebind` passed; both managed controllers were restored **ready/disarmed/idle/no held keys**. In independent 60s and 90s samples, Lab1 delivered **82 + 126** ordered HTTP200 frames (max gaps **1.026s / 1.073s**); Lab2 delivered **75 + 108** (max **1.012s / 1.441s**); **zero gaps >4.5s and zero missing sequences in 90s**. Both 600s readers terminated normally at 14:44:07Z (Lab1 seq889) and 14:44:17Z (Lab2 seq809). **Not a 480s movement pass:** Lab1 still had scoped/full-source gaps and 6GiB `read-failed`/time-budget errors; Lab2 scope was fresher, but native XYZ/movement eligibility remains unproven. The 256KiB chunk experiment was rejected live and reverted to 64KiB. Prior Lab2 480s observer failure remains strict FAIL due latest-only polling skip (seq963→967); sequence-preserving journal and 480s fresh observer are next. See [short handoff](handoff-2026-11-08-async-fullscan-cadence.md).

**08:21 EST NOVEMBER 8 — LAB2 LIVE READER + RR2-OWNED ADDON FEEDBACK WORKING (NO MOVEMENT):**
Hardened single-file .NET10 reader SHA256 `CEF295D4730234A022264B8453C70AECCCCF7A3A92127FFF8359759840ABA4AA` (118,011,744 bytes) completed an independent 90.012-second Lab2 smoke with **terminal receiver sequence 73, HTTP 200, no delivery error**; prior binary failed after 4.345 seconds with a guest file-access denial. The precise old handle conflict is still unproven. A fresh 900-second Lab2 reader PID 9832/nonce `20687e047cd94ffa83c19cd1896b26f7` passed exact game/build admission, with planned expiry 13:26:58.912Z. Screenshot-reviewed `/rr2guide rebind lab2` returned **`Rebound lab2; waiting for the new reader`**. Receiver confirmed the same new nonce, advancing outer sequence (309→347), advancing in-addon full sequence (99121→99186), source `bound`/`fresh`, HP `10635/10635`, and addon XYZ `(7182.460,820.520,3159.670)`. A source pin and CLI `--scope fast` retrieval returned `fresh-scoped` with ~618 ms receipt age, `snapshotOnly=true`, **`gameReady=false`**. This establishes live addon-backed retrieval, not native XYZ qualification, movement eligibility, or 480-second continuity. Lab2 controller was restored and independently verified ready/disarmed/idle/no keys; Lab1 controller remained ready/disarmed. Strict 480-second observation requires a reader with at least 525 seconds left after pin/console setup, so this session is too short by the time binding completed; use a new longer reader after the current one expires.

**07:49 EST NOVEMBER 8 — BOTH LABS’ REVIEWED CONSOLE TESTS; CONTROLLERS RESTORED (NO MOVEMENT):**
Lab2 current reader nonce `66362c2cb4c04aa4a919983ecf10f7fd` received the game's exact `Bound lab2; manual feedback only` confirmation after screenshot-reviewed VNC input. That establishes addon command acceptance, **not** fresh source-backed receipt: the last inspected Lab2 receiver frame remained sequence 4 from 12:28:53Z, predating binding. The nominal expiry was 12:48:49Z, but Lab2's final receiver receipt actually recorded termination at **12:28:53Z / 4.345 seconds**. Read-only guest stderr recovered the exact failure: `Live reader failed: Access to the path is denied.` followed by the same denial while saving termination. Receiver HTTP delivery succeeded. Freshness/movement acceptance was never established.
Lab1 new reader bind `7ece4f68298d4c1086887c2ca35e4d3b` was explicitly refused as `Already bound. Reload the UI before switching a new reader.` The reviewed `/reloadui` succeeded, but LuaPad’s startup panel then occupied the screen, so the protected chat-open review declined further input; this reader expired at 12:47:58Z unbound. The source-supported `/rr2guide rebind` (same lab, unused new nonce) was not attempted and should precede UI reload next time when already bound. Both managed controllers were gracefully restored and independently verified **connected / ready / disarmed / idle / no keys held**; VM/game processes unchanged. `C:\\work\\riftreader2\\.venv` now contains isolated pinned console requirements; project files and user untracked energy script remain preserved. [Small handoff](handoff-2026-11-08-lab-binding-refresh.md).

**08:02 EST NOVEMBER 8 — ATOMIC LIVE-SNAPSHOT HARDENING (OFFLINE ONLY):**
`LiveOutput.WriteAtomicAsync` now uses a per-write GUID temp and retries only transient destination access-denied/sharing/lock faults around the atomic replacement for at most one second, with cancellation and original-error-preserving cleanup. The Lab2 failure plausibly overlapped readiness polling or VMware copying `latest.json`, but the exact contending handle is **not proven**. Four Windows regression cases cover complete replacement, released/persistent exclusive locks and cancellation. Full .NET10 Live suite: **992/992 PASS**, no rebuilt reader deployed yet. Both controllers remain ready/disarmed.

**07:20 EST NOVEMBER 8 — LAB1 ADDON BOUND; LIVE FAST-SCOPED FEEDBACK VERIFIED (NO MOVEMENT):**
After a clean managed-controller stop and reviewed console input, `/rr2guide bind lab1 <reader nonce>` succeeded in game (`Bound lab1; manual feedback only`). The initially attempted `rebind` was rejected because no prior binding existed; the correct `bind` succeeded. Lab1 addon/receiver now match current RIFT PID 6820 and reader/receiver instances and deliver advancing source-backed HP and XYZ candidate observations (e.g. HP `9010/9010`, XYZ `(7450.370, 864.310, 2984.610)`). The Lab1 managed controller was restored and independently confirmed ready, disarmed, idle, and key-free; Lab2 remained unchanged.

Strict `scripts/read-live-receipt.py --scope fast` now explicitly selects the existing recent-full-scan-anchored, fresh candidate-region evaluator; default `--scope full` is unchanged and there is no fallback. Live Lab1 fast-scoped acceptance returned `fresh-scoped`, `snapshotOnly=true`, `gameReady=false` (receipt age ~814ms, anchor age ~7.68s), and focused CLI tests passed **18/18**. The full scan is intermittently expired while fast scans advance. The 60-second freshness-observer attempt failed closed because its mandatory minimum is **480 seconds**; sustained-freshness/movement eligibility remains **unproved** and needs a new bounded reader lasting beyond that window. No character movement, combat, VM lifecycle, reload, or controller safety bypass occurred.

**06:49 EST NOVEMBER 8 — BOTH LABS VALIDATED AGAINST CURRENT-BUILD NATIVE REFRESH BRANCH (READ-ONLY):**
The new pinned .NET10 reader (`E9F0A3F4EC45A1C9F565A8322DEFAA6CB62A674D3B6EE9A2B27C5A43262BFBF2`) ran the exact `sample-current-position-refresh-branch` command through the independent `--mode refresh-branch` wrapper. Lab1 PID 6820 / player `u035400012FA2D678` and Lab2 PID 10612 / player `u035400012DFEB5BC` both reported `flag=0`, `sourceGuardStatus=not-evaluated-flag-zero`, `sourceGuardEligible=null`, `status=guard-ineligible-candidate`, `passiveFreshness=unqualified`, and `movementEligible=false`. This is a sampled branch result, NOT evidence that all position writers were dormant; neither fresh XYZ nor facing has been established. Immutable native report SHA256: Lab1 `20B750912E661BD7BAA824F43CE9DD8448FD92A014A1196F1837BE3B2E334BFF`, Lab2 `7DF420C0071E01745D0470933EEE481021B29869CC8F1E51B16517C70BA70326` under `artifacts/native-xyz-lease-20261108-0213z-7b942e6a/runs/refresh-branch/{lab1,lab2}/`.

Lab2's first health probe correctly refused to publish after its 16-byte ownership check caught a changing revision/clock with stable true owner. Probe now pins only the actual 8-byte owner pointer, separately rechecks wrapper revision/clock, and fails closed on changed inputs. Live Lab2 retest succeeded with stable, type-checked *candidate* HP `10635/10635`, Energy `100/100`, and cached XYZ `(7182.457, 820.523, 3159.667)`. Lab1 receiver did receive a bounded live reader stream, but the addon remained `unbound` (`matching-challenge-not-found`), and the reader terminated at its 720-second deadline. Controller was busy; screenshot/console admission failed. **No movement, combat input, reload, or reboot was performed.** Python integration tests: **98/98 passed**. Next: obtain a fresh same-instance addon feedback pin before guarded movement; keep the flag-zero native branch as candidate-only.

**23:49 EST NOVEMBER 7 — EXACT 0x6136B0 GUARD + SECONDARY RENDER-POSITION CONSUMER MAPPED; 1303/1303 TESTS PASS:**
The read-only current-build refresh-branch candidate reader now verifies the
flag-branch source-component backlink and samples the exact `0x6136B0` operands:
source `+0x48` context pointer, signed nested `+0x24` value, and source
`+0x58` provider presence. It reports candidate eligibility separately from
writer execution; handle branch is explicitly not applicable, top-level flag
zero is not evaluated further, and missing operands remain unavailable rather
than zero. Self-source owner mismatch no longer publishes a source candidate.
The JSON contract is now v2 with lossless context hex and explicit
`sourceGuardStatus/sourceGuardEligible`. Focused branch tests passed **42/42**;
full .NET10 suite passed **1303/1303** (Live 923 + Core 380), Release.
The bounded actor/render path is now more precise: `0x613800` calls
`0x6996C0`, reads secondary cache `+0x88` via `0x698440` and transform
`+0x94` via `0x698410`, then passes them to `0x687320`. That routine adds
actor offsets and writes actor translation `+0x3BC/+0x3C0/+0x3C4`; this is a
downstream consumer of secondary cache, not an independent primary XYZ writer.
No live native read/deployment occurred. Both labs remain operationally ready,
but the latest readiness packet reports no advertised native-read lease
capability and Greeting Jimmy has not relinquished any live reader; live sample
remains blocked pending explicit cross-chat/foreign-reader quiescence and
separate admission. Continue bounded offline destination-matched writer tracing.

**23:28 EST NOVEMBER 7 — CURRENT-BUILD XYZ WRITER ROUTES DECOMPILED (STATIC ONLY):**
Focused Ghidra 12.1.2 headless analysis of exact executable SHA
`1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`
decoded 669 instructions / 2,614 instruction bytes across eight bounded
routines; ten related helper windows were also decompiled. The expanded
[writer-route evidence](reference/current-native-xyz-writer-evidence.md)
now documents both `0x6996C0` primary-cache update routes, the exact
`0x6136B0` alternate-provider predicate, and the `0x612EE0/0x6126F0`
conditional source-object path. Helper checks distinguish matrix/actor
transform consumers from primary component XYZ stores. The 49/49 historical
position-component cohort still had `+0x100=0` and `+0x108=0`, so neither
known update branch was eligible in those captures; this is historical, not
current runtime proof. Pseudocode exports are retained under
`artifacts/rea/ghidra-v5-pseudocode.txt` (SHA
`78ad0d1edb84eba9dcf309911c0117df17369f1ea0b85230608e1f248fea30b1`) and
`artifacts/rea/ghidra-v6-pseudocode.txt` (SHA
`2cb270ce303de75afab4e9721b80c2313988945d9ee32a53763bbacd0c42a35b`).
A separate instruction-level V7 dump (SHA
`ca66aca8543b4e2f0b70f7669025c0d3fe419c4a0864a7ae9832ac625e1ac530`)
confirms the register flow through `0x6A0040 -> 0x612EE0 -> 0x6126F0` and
the fallback `0x698460 -> 0x6996C0`; the fallback may re-enter the updater on
a selected component, but live pointer identity/recursion depth are unknown.
No live game/VM/process read, controller, input, addon, reload, deployment or
restart occurred. Current branch admission, actual writer execution, other
external writers, passive freshness, changed-state and full-game restart remain
unqualified. Next: continue bounded destination-matched store tracing offline;
any live branch sample requires fresh process/lease admission and cooperative
reader quiescence. See
[writer-route continuation handoff](handoff-2026-11-07-native-xyz-writer-route.md).

**LATE NOVEMBER 7 — XYZ BRANCH RETRIEVAL + TRACKING + CONTROLLER RECOVERY (SOURCE/host-only):**
Two milestone commits `9a62ced` (new leased `sample-current-position-refresh-branch`,
lossless wrapper schema2, per-segment XYZ delta counts and offline raw-orientation
comparison) and `641256c` (Windows closed-loopback-port 10035 table fallback)
are pushed. Root verified **28/28** registered CurrentBuild CLI sample command
lease callsites; prior agents and generic routes remain nonparticipants.
Full .NET Release **1273/1273 PASS**. Full Python under repo-local Lua5.1/lupa2.8
**2100 run, 2 skipped, 0 errors**: historical Mana source SHA remained pinned;
only synthetic test fixture isolation changed (commit `0ffb812`).
Retained Lab1 30-row XYZ replay has 29 equal admitted pairs and
zero unequal; cached candidates are NOT independently fresh or motion-qualified.
New host-only compact single-file reader SHA256
`C1D9B75DD09096E0C98101D4795E7C4B78A56F518310F34863D6FC2315EB9FDA`
(52,252,619 bytes) passed `--help` and synthetic native bundle smoke;
matching agent.zip SHA256 `94C92F693162BB6C9DA3D736F2975D7FC98D8E5AAABAA1361E07403236DB4692`
(46,807,306 bytes), ZIP integrity pass, **neither staged/deployed**.
Read-only current host probe confirms no TCP listeners on configured RR2
controller ports 49811/49921; foreign-reader state and guest agent capability
are UNKNOWN, so no controller start or game/VM input was attempted.
Greeting Jimmy shared a separate source-hashed review
`docs/xyz-jimmy-lease-review-2026-11-07-a087.md` (independent 40/40 Python,
51/51 .NET) confirming cooperative-lease limits, unbounded position/zone
cross-field skew, and no live admission. Preserve separate position and zone
candidate timestamps until controlled live skew/freshness evidence exists.
Root continuation in [short Markdown handoff](handoff-2026-11-07-xyz-tracking-root-v2.md)
and [machine JSON](handoff-2026-11-07-xyz-tracking-root-v2.json).

**21:23 EST NOVEMBER 7 — OFFLINE XYZ TRACK SEGMENTS + HOST PACKAGE:**
New `scripts/summarize_native_xyz_track.py` reuses the existing projector to
report source-hashed contiguous candidate path and net XYZ displacement, but
withholds totals across gaps/identity boundaries. Root + worker focused tests
**5/5 PASS**. Replay of retained Lab1 30/30 owner-key trace found 29 zero
sample-to-sample deltas, 0 candidate path/net displacement; that is NOT proof
of no physical motion or advancing source freshness. A new host-only agent.zip
(47,958,337 bytes, SHA256 `33E3BD0D42FD6F6AE3960B5CEDCA3C779F1E97F95F5673ABE47385F3DF47359D`)
packages the immutable DCFC17... reader and matching two-field descriptor for
the managed-fleet-20261029 root; archive CRC and payload hashes verified, **no
VM staging, agent update or live data**. The RR2 Lua baseline producer still
calls `Inspect.Unit.Detail` about every 0.5s regardless of reference nonce, so
unbinding does NOT establish API-quiet native XYZ freshness. Guarded
managed-lab launcher now offers opt-in `--require-native-read-lease`, requiring
exact integer v1 capability after restart; **24/24** focused offline tests
passed. It does not prove deployed binary identity or authorize maintenance.

**21:16 EST NOVEMBER 7 — IMMUTABLE XYZ READER HOST-ONLY RELEASE:**
New .NET10 single-file executable published at
`artifacts/native-xyz-lease-20261108-0213z-7b942e6a/publish/RiftReader2.Live.exe`,
SHA256 `DCFC17E18A4F361095B5701AB31CDF566664178781E0740FCC8969D2C61957FD`
(117966688 bytes); `--help` and synthetic host-only native-published smoke
passed (exact bundle hash, PE header, stale epoch/no-overwrite/sidecar checks).
Location-pair host wrapper now pins these bytes; no VM agent was replaced.
Complete .NET solution **1267/1267 PASS**. Full Python discovery **2076 run,
10 errors, 2 skips**: all ten share unchanged mana-screenshot reviewed owner-probe
SHA mismatch; focused XYZ Python264 run/262 pass/2 skip remains green.
Full format verification is blocked by already-minified ExperienceValues source
at HEAD (also newly edited lines); no broad reformat was performed.

**21:12 EST NOVEMBER 7 — XYZ NATIVE-READ COOPERATION (SOURCE ONLY):**
A machine-local, per-game-epoch cooperative `NativeReadFileLease` now gates the
current-build position, orientation, location-context, paired-position,
paired-zone, selected-target, vitals and zone-seed CLI readers plus persistent
guest native-vitals/native-xyz capture source. Exclusion is keyed by exact
PID/start/build SHA; lease scope includes session disposal. Combined Release
.NET tests **887/887 PASS** and selected XYZ Python tests **264 run, 262 passed,
2 skipped**. Real OS file-share contention and abrupt child-process release were
tested offline; a symlink-creation privilege failure left the new reparse
rejection test conditional, NOT exercised. **Not deployed or live accepted**:
older installed agents/readers do not cooperate. All 27 registered CurrentBuild CLI commands
and the newly guarded agent action body now participate in source, but generic/legacy native routes still bypass this lease. Keep all shared-lab
read/input owner coordination, exact-identity and STOP controls. Source-only
host launcher transport/guard hardening passed focused offline tests; no new guest binary was copied.
[Native-read handoff](handoff-2026-11-07-xyz-lease-greeting-jimmy.md).

**20:47 EST NOVEMBER 7 — INDEPENDENT PLAYER/TARGET RAW ZONE KEYS:**
New current-build read-only `CurrentBuildPairedZoneKeyCandidateReader` now
brackets separately owned 0294 `owner+0x150` raw keys for self and selected
target around the existing guarded paired XYZ acquisition. A matching key is
ONLY `matching-zone-key-candidate`; target-health absence preserves target XYZ
with zone unavailable. Public zone ID, world instance, atomic same-world
geometry and passive source freshness remain UNAVAILABLE. The bounded
`sample-current-paired-zone-key` command is registered in source but NOT
deployed or game-tested. Full Release .NET suite **699/699 PASS**; no gameplay
input, controller/agent restart or VM maintenance. A separate audit found the
standalone guest CLI does NOT share the current persistent agent's native-read
lane; exclusive cross-process acquisition is a live acceptance prerequisite.
No current resident agent/guest runner is claimed to honor a new lock.

**20:33 EST NOVEMBER 7 — XYZ MULTI-SOURCE AND FAST-TRANSPORT SOURCE CHECKPOINT:**
The exact-current-build native location, optional zone, selected-target pair,
raw orientation and offline reference-correlation commands/helpers are now
implemented or registered in source. The persistent guest `native-xyz` and
host `/api/native-xyz` routes reuse existing identity/authentication and the
native-read/action interlock; this is a **bounded one-shot candidate route**,
not deployed continuous telemetry. Final full Release .NET suite
**681/681 PASS**, after one unrelated pre-existing allocation-sensitive scanner
test failed intermittently (isolated1/1 and full retry681/681 both passed).
Python XYZ-family discovery **197 run, 195 passed, 2 skipped**, exit0;
focused fast-host 48/48 and guest dispatch/read-lane 32/32 passed synthetically.
The separately SHA-pinned BE2529... reader and earlier Lab1 receipts remain
unchanged; newly wired commands/agent endpoints have NOT been published to or
measured in a VM. Native-xyz zone is unavailable; ≥3s response is rejected
AFTER a blocking call, not actually canceled at3s. Guest/host clock tolerance
is ±5s, not measured synchronization. This current route is not qualified for
sustained sampling, locomotion feedback or restart durability.
A separate **HOST-ONLY** .NET10 single-file candidate release now exists at
`artifacts/native-xyz-location-pair-20261107/publish/RiftReader2.Live.exe`,
SHA256 `73AAA4AF4BE94F5D1A7BA60F0601972E3EEA9B32202B902B6FE0C46106AB2CA7`
(117815136 bytes), with successful `--help` smoke. It has NOT been copied to
any guest or swapped into the running fleet; the prior BE2529... pinned reader
remains the only newly accepted live Lab1 native XYZ binary.
Greeting Jimmy independently extended
`docs/xyz-jimmy-findings-2026-11-07-anchor-review-a086.md`: exact-build
0x6996C0 static cache-writer branches require a *different* source selector
metadata RVA `0x2F57918`. Retained Lab1 roots omit that RVA; no fresh
branch admission, actual writer execution or API-quiet window is established.
Do not treat conditional source+0xF8 as a universal player-world owner.
A new bounded read-only refresh-branch candidate reader now returns explicit
handle-branch unavailable, flag-source candidate, or guard-ineligible status,
without invoking native getters or claiming actual writer execution; 13
focused synthetic tests passed.
Greeting Jimmy and independent root peer checks now show two-lab historical
source-selector index46 with SELF slot46 absent; all known conditional
`0x6996C0` XYZ-writer branches are guard-ineligible in a rigorously checked
**49/49 pointer-selected position-component captures across seven historical
game epochs** (the narrower Jimmy original single-chunk subset was26/26).
The independent audit resolves the correct position chunk by entity selector,
component table and pointer even in multi-chunk reports; no parse/hash/backlink
errors or nonzero branch guards were found. These historical receipts do
not prove current runtime guards or absence of other engine writers.

**20:22 EST NOVEMBER 7 — CURRENT-BUILD XYZ TRACK WITH UNIT IDENTITY LIVE:**
[Operator guide](reference/current-native-xyz-tracking.md) and
[Greeting Jimmy shared coordination packet](handoff-2026-11-07-xyz-greeting-jimmy.md).
Root's newly published .NET10 reader SHA256
`BE252929D846AA0BB696D003116AB9D8ACAA23E5D411D68F913A92CD08919A5E`
(117757792 bytes, immutable `artifacts/native-xyz-unit-20261107/publish/`)
passed --help, 602/602 full Live .NET tests and 45/45 focused Python tests.
Lab1 newly copied that reader and returned **5/5** position samples under fresh
PID6820/start639296903905448486, build `1935A05C...`; all five sampled
the SAME owner key `u035400012FA2D678` and cached XYZ
`7450.3677,864.3101,2984.6113` over2.108s. Max read98.2754ms,
sample-start gap533.3391ms. Source receipt
`artifacts/native-current-sampler-20261105/runs/lab1/7d5b868c40664a0cb95e2c6ce0892cfb/samples.json`,
SHA256 `FC9DC02D1692BECA28ACF9F7F7A8B492D2AEC04A23FB87CC4CFF4495A4009772`.
A second NEW-reader Lab1 run completed **30/30** on the same sampled key
`u035400012FA2D678`, no XYZ change, 19.3873s span, max read375.6047ms
and maximum sample-start gap778.9411ms. Pinned guest reader was reused.
Receipt `artifacts/native-current-sampler-20261105/runs/lab1/d2d11975e54b41bf9155a90269c6703b/samples.json`,
SHA256 `254A4E86B80612A22957B46AE2E162FF9FA776779253115861B3AD2818B4E4AD`.
Cadence is measured, not promised; no changed-state/passive-freshness
qualification follows.
Earlier old-reader Lab1 run did15/15 in6.997s, source SHA98AA5218... but
did NOT expose unit keys. Offline track projection, XZ-planar/Y-vertical
distance, candidate velocity, relative-target geometry and raw orientation
descriptors now have synthetic tests; missing world/zone/clock evidence keeps
cross-source relative output unavailable. No input/controller/reload/restart
was used. **Native XYZ remains cached candidate data: no changed-state,
API-quiet passive refresh, uninterrupted player continuity, body heading or
current-build full-game restart qualification.** Greeting Jimmy independently
wrote a reviewed shared-repo report `docs/xyz-jimmy-findings-2026-11-07-anchor-review-a086.md`:
ordinary RR2 producer can call `Inspect.Unit.Detail` on a~0.5s game-time
cadence, which may refresh the same cached XYZ. Merely unbinding a reference
nonce does not establish an API-quiet interval. Root acknowledged this in the
shared packet and assigned branch-admitted cached-XYZ writer tracing. This
proves file-based coordination, not direct cross-chat message delivery.

**19:33 EST NOVEMBER 7 — TWO-LAB BUFF GROUPING INPUT LIVE:**
[Saturday-night discovery handoff](handoff-2026-11-07-saturday-night-discovery.md).
The new signed state+80 raw input was observed in all52 sampled buff nodes:
Lab1 28 values+1; Lab2 21 values+1 and three0. Both guest native captures
exited0 under fresh exact game identity, with no RIFT input/reload/controller.
The reader was SHA-pinned; C# focused19/19 and Python buff7/7 passed.
Legacy/new/timing source-reader selection was repaired after independent review.
Lab1 also yielded20 stat selectors/40 raw values on demand. Buff List/stack
grouping, live variant selection and restart/changed-state qualification remain
open; do not infer counts from sentinel or API scratch.

**19:21 EST NOVEMBER 7 — ON-DEMAND NATIVE PLAYER CONTEXT VERIFIED LAB1:**
`python -B scripts/sample_current_native_player_context.py --lab lab1`
now returns validated `values.level`, `values.combat`, and `values.target`
directly in structured JSON, retaining raw-candidate/status semantics and
process/build/receipt identity. Fresh Lab1 PID6820/start639296903905448486,
game SHA1935A05C..., observed level raw41, combat false/raw0, target getter
zero/unavailable; native acquisition7.771ms. Guest reader was hash-verified and
reused, not redeployed. Receipt:
`artifacts/native-player-context-20261107/runs/lab1/af0aded499db4368947aa4090836c17b/samples.json`
SHA476EBCAC9CA63AB0CC2388C42B55A0B9C7A63BCE4014B1453CA4102B3A08BA38.
Two focused projection tests passed; no input/reload/controller action. Values
remain candidates, without changed-state, API or full-game restart proof.

**18:53 EST — LAB1 MOUSE LIVE ACCEPTED; DISCOVERY AND RETRIEVAL FRAMEWORK:**
[Current mouse/setup continuation](handoff-2026-11-07-lab1-mouse.md).
Host vncdotool capture, reviewed pointer move, and reviewed Browse/Close clicks
succeeded;11 focused tests passed. Fresh same-SID canonical interactive login
resolved VMware's username-spelling mismatch without credential changes.
Button release/disconnect/mutex cleanup verified; controller absent and queue
blocked/unheld/no pending Lab1 request. No reload/cast/bind/deployment.
Joey clarified the product purpose: practical discovery PLUS reliable on-demand
retrieval of wide-ranging data. AGENTS.md now distinguishes findings, working
retrieval capabilities and outstanding qualification; refinement remains optional.
RR2 and RRE are parallel complementary efforts; the RRE repo is a valuable
framework information source, with separate ownership and explicit provenance.

**17:23 Eastern - CURRENT CONTINUATION AND VERIFIED CLEAN CLOSE:**
[Short native-discovery handoff](handoff-2026-11-07-1700-native-discovery.md).
All root lab jobs terminal. RRE0.2.3 CLI exit0/54records and explicit clean return
independently verified17:18:38; controller absent, queue BLOCKED/no holder.
Observed factors support20/21 positive range values conditionally; energy variants
remain explicit. Scheduled extended window ends17:26:48 Eastern. No new live
operation is pending; current phase is final findings/commits.

**SC625 TRIAL2 CLEAN RETURN VERIFIED17:06:12 Eastern.** Root checked exact
return/recovery SHA, controller absent, queue BLOCKED/no holder and matching VM.
Passive RR2 reads resumed; RRE offline, no new grant. Original CLI failure remains
failed despite successful acquisition/cleanup; BOM journal-parser fix/replay is
offline only. Receipt artifacts/lab2-rre-sc625-trial2-handoff-20261107/after.json.
[Use the shorter current continuation](handoff-2026-11-07-1700-native-discovery.md).
The older hold notices below are historical and resolved.

**17:05 Eastern - SHORT CONTINUATION:** [Current native-discovery handoff](handoff-2026-11-07-1700-native-discovery.md).
Lab2 remains HELD pending RRE explicit clean return; trial2 acquired/cleaned but
C# decode failed, no live retry. New direct range/energy factor reader verified
offline and ready after return. Current goal ends17:26:48 Eastern.

**ACTIVE SC625 TRIAL2 HOLD16:56-17:11 Eastern /21:56-22:11UTC.**
ALL RR2 Lab2 operations are HELD until explicit independently verified clean
return. Root16:56:12 checked controller absent, queue BLOCKED1/no holder and
matching VM identity; all RR2 native jobs terminal. Source fix84c711a separates
identity/output namespaces; reviewed0.2.2 DLL B8D297866CF92BD30F4A987E72D5CD6A6822AC1952D2AD8C960B9995D19CCC04,
helper4F3315324DF204D9C40F0477A65578B3126BA5C8DB74CFB159C9E9E739D95154,
all12 source/all5 release hashes verified. Before/release receipts:
`artifacts/lab2-rre-sc625-trial2-handoff-20261107/`. Scope: one fresh reviewed
manual Capture and one0.2.2 acquisition, unchanged Collector0.4.13, no new API
calls/deploy. Preserve strict54-record gate, STOP/releases, scoped cleanup and
process journals. No auto-retry, controller start, queue reset or forced release.
The prior failed trial remains failed. End time alone is not a return.

**16:49 Eastern - ALL40 STATS MATCH HISTORICAL API; RANGE INPUTS CAPTURED:**
Lab2 native20 pairs agree with the retained64-minute-earlier SC628 values.
Typed range config min5/max105 identifies Toggle Auto Attack special key;24
selected definitions yielded actual tags and Energy flags. The mode0 self-source
factor remains unobserved; raw entry5 is not a multiplier claim. RRE is offline
after verified SC625 failed-trial cleanup/return; no new window is granted.
[Receipts and next discriminator](handoff-2026-11-07-native-discovery.md).

**SC625 CLEAN RETURN VERIFIED16:41:03 Eastern; passive RR2 reads resumed.**
Root verified control-return.json and hash-bound recovery inventory: zero exact
UUID residual files and zero owned native processes, no unreadable native command
lines. Existing fleet-agent PID3252 was outside scope and untouched. Independently
checked controller ABSENT, queue BLOCKED1/no holder and matching VM identity.
Receipt `artifacts/lab2-rre-sc625-handoff-20261107/after.json`. Failed trial remains
FAILED/liveAdapterAccepted=false; original quarantine receipts unchanged. RRE is
OFFLINE until a new grant; no automatic retry, controller start or queue reset.
The hold/quarantine notices below are historical, resolved by this explicit return.

**SC625 FAILED TRIAL / LAB2 QUARANTINE - 16:37 Eastern.** Reader invocation
21:34:41-21:35:17Z exited2 (SessionError); guest cleanup reports missing snapshot
process journal/unverified residual. RRE reports identity/output filename collision
before native launch as likely cause. This is not a successful adapter acceptance.
ALL RR2 Lab2 operations remain HELD. RRE may perform only scoped exact-UUID
process/file recovery for f7dacbf40f9d4a6597edad723f5da20b and STOP/release cleanup;
no experimental retry, Capture or reload. Require raw recovery and explicit clean
return, independently verified before resuming. Failure receipts:
`C:/work/rre/artifacts/sc625-live-adapter-20261107-1627/acquisition/`.

**16:34 Eastern - SOUL RECALL CANDIDATE RECONCILED:** Fresh native base3600000ms
and typed modifier factor2/coefficient-300000ms reproduce3000.000244140625seconds,
equal to the historical API value. Separate capture times; no changed-state,
freshness or restart qualification. Lab2 native stats matched all10 retained API
baseline values. Sammie315 acknowledged the next queue and dispatched six lanes.
**LAB2 HOLD16:32-16:47 Eastern:** RRE SC625 exclusive window; no RR2 Lab2 operation
until explicit verified clean return. Reader0.2.1 amendment source/hash-verified.
[Current handoff](handoff-2026-11-07-native-discovery.md).

**16:05 Eastern — XP, ZONE AND MODIFIER CHECKPOINT:** Corrected Lab2 zone ID
matches the retained SC628 projected value; old wrong-address NULL claims are
withdrawn. XP raw candidates are Lab1 144585/245308/rested0, level41, and
Lab2 53375/289389/rested0, level43. Lab2 has one raw mode4 cooldown modifier;
its applicability and result remain unresolved. Six Sammie specialists and
a coordinator delivered stat selector/owner research; root implemented a stats
reader. First Lab1 capture subsequently passed: armor1163, attackpower20,
spellpower678, attackcrit20, spellcrit235; ordinary/unbuffed pairs equal. These
are raw candidates with no API/units/freshness/restart acceptance.
[Details](handoff-2026-11-07-native-discovery.md).

**LAB2 RETURNED CLEANLY — 2026-11-07 15:46:56 Eastern:** SC628 API field capture
completed and root verified return/mode. Passive reads may resume; controller
remains absent, queue BLOCKED/no holder. RRE awaits any new ownership window.
[Current ownership note](handoff-2026-11-07-lab2-rre-window.md).

**CURRENT DISCOVERY CONTINUATION — 2026-11-07 15:19 Eastern:**
[Short native-discovery handoff](handoff-2026-11-07-native-discovery.md) has the
working commands, verified results, accepted selected-target capture and remaining
time window. Preserve its practical discovery priority and existing owners/gates.
Joey extended the current goal by FOUR HOURS: new end17:26:48 Eastern today.

**LAB2 RRE WINDOW RETURNED CLEANLY:** Root verified return and actual mode at
14:51:45 Eastern. Passive native reads resumed; controller stays stopped,
queue BLOCKED/no holder. Prior addon/nonce assumptions require fresh evidence.
[Ownership transition and caveats](handoff-2026-11-07-lab2-rre-window.md).

**15:53 Eastern — ZONE SOURCE CORRECTED:** Earlier NULL receipts sampled wrong
RVA337EBF8. Four producer references prove336EBF8, so actual provider absence
was not established. Corrected reader passed12 focused cases. Lab2 candidate
`z0000000CB7B53FD7` matches the separately captured SC628 API zone ID; the
observations are minutes apart, not freshness/restart or producer-auth proof.
[Receipt and limitations](reference/native-player-context-candidates.md).

**15:00 Eastern — SELF NAME/CALLING CANDIDATES:** Names Trio/Bolinao captured
independently on Lab1/Lab2; Lab1 raw calling3 maps to mage on this build. Lab2
calling raw4 maps to rogue; Lab1 race key1/provider resident seed also completed.
Typed race cache/name-decoration followups underway. Checkpointf6cea6f committed
the name/zone readers and Lab2 buff followup (21 keys,11 names/10 unavailable).
[Player receipts and limits](reference/native-player-context-candidates.md).

**15:17 Eastern — TWO-LAB RACE/SHARD CANDIDATES:** Both labs yielded typed race
token mathosian and current-shard name Deepwood. Exact Inspect.Shard registration
was proved; raw lookup1704 is not a publicID. Localized race seed and raw experience
seed first captures are running. Independent current API/freshness/restart remain
open. [Receipts](reference/native-player-context-candidates.md).
User authorized cross-chat coordination; RRE historical packet/all7 source hashes
verified. A minimal future API field expansion is being prepared by its owner;
no new Lab2 window granted yet. [Online reference limits](reference/native-api-reference-research-2026-11-07.md).

**14:23 Eastern — LOADED FIELD FIX LIVE ON BOTH LABS:** Corrected a fixed file
ordinal assumption by validating/searching the complete loaded field table.
Lab1 all28 andLab2 all24 buff timing candidates captured, all durations0. No
active positive timers or API publication claimed. [Receipts](reference/native-buff-candidates-2026-11-07.md).

**14:19 Eastern — SOLE NATIVE BUFF LIST CANDIDATE:** Typed visibility read
excluded27 hidden-kind rows and passed Rested's ordinary-source candidate ID
b80000003086737D6. Grouping cannot suppress the sole passing object. This is
not independent API/UI acceptance. [Receipt](reference/native-buff-candidates-2026-11-07.md).

**14:05 Eastern — FIRST BUFF TIMER INPUTS LIVE:** All28 begins and reference
profiles captured; six tick durations are0, not active positive timers. The22
dynamic refs match065A, so the statically resolved float+24 path is the next
small capture. [Receipt and exact limits](reference/native-buff-candidates-2026-11-07.md).

**14:00 Eastern — BUFF DEFINITION NAMES LIVE:** All22 distinct keys typed/named,
all28 node relationships preserved/rechecked. Kind4 maps to Rested; kind1 includes
passive soul/talent effects. No API-selected name or visibility claim.
[Receipt](reference/native-buff-candidates-2026-11-07.md). First timing capture running.

**13:53 Eastern — NATIVE BUFF SEED LIVE:** Lab1 captured28 raw nodes in12.29ms;
27 kind1 are excluded by the List path, one kind4 remains a visibility candidate.
Three actual timer profiles captured. No API-visible count, name or timer values
claimed. [Receipt and next useful reads](reference/native-buff-candidates-2026-11-07.md).

**13:52 Eastern — RESTRICTION SHORTCUT CLOSED:** The self-owned restriction array
was empty, so its nonempty-array rejection cannot select variants. No full-engine
follow-up; winner remains unknown. Native buff telemetry is the next useful track.

**13:43 Eastern — LIVE COUNTEREXAMPLE CLOSES LEVEL SHORTCUT:** Effective41 and
typed exception/cache guards captured; all12 referenced definitions instead have
requiredLevelRaw0. No above-level first-variant exclusion applies. Guards matched
before/after; winner remains unresolved. [Receipts and limits](reference/native-ability-variants-2026-11-07.md).

**13:33 Eastern — ALL REFERENCED VARIANT DEFINITIONS RESOLVED:** Lab1 all12 and
Lab2 all16 keys typed/named with before/after ordered parent rechecks. Captured
Blight base cooldown8/30s, Splinter Shot zero-path/1500ms and On the Double0/40s
differences. Candidate inputs only; no selected-winner or learned claim.
[Receipts and next guards](reference/native-ability-variants-2026-11-07.md).

**13:26 Eastern — ORDERED ABILITY VARIANTS LIVE:** Lab1 captured six type078A
parent abilities, each with two typed0061 variant keys. Catalog122/119 names,
all43 filter rows named, zero decoder failures,16.22s span. No chosen-variant
claim. Lab2 independently captured eight parents/two typed keys each,134/121
names, zero decoder failures,23.25s span. Fresh possible-definition lookup running.
[Receipt and limits](reference/native-ability-variants-2026-11-07.md).

**13:20 Eastern — CAST FACTORY/COOLDOWN GATE DISCOVERIES:** Existing0650 definition
milliseconds feed a real primary-duration getter; the tick-snapshot0653 branch
belongs to the observed generic Use definition. [Factory findings](reference/native-cast-duration-factories-2026-11-07.md).
The cooldown Detail gate omits current fields when timerT is zero; baseline
zero values do not mean API remaining0. [Gate findings](reference/native-cooldown-static-followup-2026-11-06.md).

**13:18 Eastern — TARGET NUMERIC LEVEL50:** Fresh getter route chose the
alternate-secondary value50, superseding raw owner0. HP/XYZ/rawcombat preserved;
public/displayed level remains unverified. Eight focused cases passed.
[Receipt and limits](reference/native-player-context-candidates.md).

**13:13 Eastern — TYPED TARGET RAW CONTEXT:** Target owner0294 passed, raw level0
and combat byte0 captured with HP/XYZ retained. Raw level is not public/displayed
level; alternate component selection remains next. No self-presentation shortcut
or input. [Receipt and limits](reference/native-player-context-candidates.md).

**13:11 Eastern — MODE-SELECTED TARGET NAME:** Fresh mode1/formattingFlag0 anchors
support **Normal Practice Dummy** as the selected base-name candidate, with the
traced post-copy formatting bypassed. Capture36.257ms. Independent UI/API,
freshness and restart remain unverified. [Receipt](reference/native-player-context-candidates.md).

**13:07 Eastern — TARGET RAW FALLBACK NAME CAPTURED:** The guarded template cache
read returned **Normal Practice Dummy**, with typed record/name references and
stable target/provider/TLS/cache anchors, in34.713ms. Localization key1290053851
missed the resident dictionary; raw fallback is separate from active/API name.
Lab2 selected-target command independently returned honest unavailable/null fields
for its guarded zero target. [Receipts and limits](reference/native-player-context-candidates.md).

**13:03 Eastern — SELECTED-TARGET XYZ CANDIDATE:** The repository command passed
with the cached reader: target`u80000002CD0034D1`, XYZ7428.7246/863.526/2950.8438.
Exact-target ownership and position bytes were checked; no freshness, restart or
action qualification. Name-route diagnostic found template key1847420318 and
dynamic provider selector623; guarded cache-only name resolution is next.
[Receipt and limits](reference/native-player-context-candidates.md).

**12:46 Eastern — TARGET NAME BLOCKER RETAINED:** Optional name capture preserved
target health but found an empty alternate string leading to an unresolved
virtual fallback. No name candidate accepted. A bounded method-address capture
is running for static analysis; no invocation or branch bypass. Cached-position
owner core remains separate until used.

**12:30 Eastern — SELECTED-TARGET VITALS CANDIDATE:** The current guarded Lab1
target resolved to a native health candidate1224100/1224100 in13.2605ms; exact
full64 key/lookup/typed health/self-target checks passed. The repository command
also passed using the cached reader. No target/input change, Mana/Energy values
or action-preflight integration. [Receipts and limits](reference/native-player-context-candidates.md).

**2026-11-07 12:14 Eastern — SELF TARGET/LEVEL/COMBAT CANDIDATES:** The repository
sampler returned Lab1 level41/target`u80000002CD0034D1` in9.375ms andLab2
level43/zero target in10.957ms; both raw combat bytes0. Owner fingerprints,
branch guards, lookup and process checks passed. No target/input change or
Action-preflight integration. Optional screenshot corroboration was blocked
at dependency admission; no UI agreement is claimed. [Receipts and limits](reference/native-player-context-candidates.md).

**2026-11-07 11:49 Eastern — RAW RANGE/CONDITION INPUTS LIVE:** Lab2's repository
catalog captured134 rows/121 names/all54 nonzero-filter rows named, zero decoder
failures, span25.09s. New min/max float inputs retain raw bits; bounded condition
vectors exposed no ID1 and eight unlabeled ID4 entries. Adjusted/equipment range,
target readiness and positive stealth semantics are not accepted. No input or
owner change. [Receipts and limitations](reference/native-ability-ownership-findings-2026-11-06.md#raw-range-and-conditions--november7-1149-eastern).

**2026-11-07 — STANDALONE RUNTIME AUDIT (DOCUMENTATION-ONLY):**
[Handoff and bounded source audit](handoff-2026-11-07-standalone-runtime-audit.md).
RR2 owns the current reference/reader/receiver implementations; Lab 1 passed
64/64 advancing RR2R1 comparisons. Lab 2/physical loaded-source acceptance,
receiver-feed freshness, obsolete movement-profile closure and restart
qualification remain pending. No game input or code changes in this audit.

**2026-11-07 11:40 Eastern — REPOSITORY CATALOG COMMAND LIVE PASS:**
`python scripts/sample_current_native_ability_catalog.py --lab lab1` completed
122 rows/119 candidate names, all43 nonzero-filter rows named, zero decoder
failures and15.36s between first/last observations. It imports repository code
only and retains SHA, identity, source, chunk, owner and command-size checks.
Lab2's earlier134-key catalog passed through two bounded chunks. See the
[current handoff](handoff-2026-11-06-owner-migration.md).

**2026-11-07 11:36 Eastern — BOTH LIVE CANDIDATE CATALOGS:** Single-session
Lab1 produced122 rows/119 names in a16.0s observation span; Lab2 produced134/121
in22.3s. All43/54 nonzero-filter rows are named and zero decoder failures occurred.
Sixty shared full IDs have no compared field discrepancies. New opt-in base
cooldown/cast inputs are captured on both labs; active cast progress, adjusted
API values, learned membership, freshness and restart remain separate. Repository
catalog entry point is being made durable. [Receipts and limits](reference/native-ability-ownership-findings-2026-11-06.md#idle-timing-and-two-lab-catalogs--november7-1136-eastern).

**2026-11-07 11:22 Eastern — ADJUSTED-COST BOUNDARY:** Lab1's Charge modifier
list pointer was stably non-self under fresh player/producer-context and process
checks. The empty-list bypass is unavailable; no final Charge amount is accepted.
Continue useful idle base cooldown/cast-time inputs while retaining the working
names/IDs/raw costs. This does not change owner or input authority. See the
[checkpoint](handoff-2026-11-06-owner-migration.md).

**2026-11-07 11:14 Eastern — BULK NAMES / RAW COSTS:** Lab1 native dictionary
capture returned114/114 keys in25.493ms; all decoded under the strict shape.
Joined122 rows have119 candidate names and43/43 named nonzero-filter rows.
The expanded cost reader captured122 records37.899ms:55 empty vectors,
62 verified1E2B raw Mana/Charge inputs and5 typed-unhandled1E2D children.
No adjusted-cost, learned-membership, atomic/freshness or restart qualification.
Owners and STOP/release gates preserved. [Receipts and next step](reference/native-ability-ownership-findings-2026-11-06.md#bulk-native-names-and-raw-costs--november7-1114-eastern).

**2026-11-07 11:06 Eastern — EIGHT CURRENT DICTIONARY CANDIDATES:** The resident
dictionary capture and bounded decoder recovered all8 requested locale1 text
candidates, including Break Free and Soul Recall. Three exactly match the separate
typed-cache text/locale. The observed record shape is parsed strictly; other
shapes remain unsupported. No getters/fallback calls or game input. Bulk native
dictionary capture and opt-in raw ability costs are the next practical slices.
[Evidence and limits](reference/native-ability-ownership-findings-2026-11-06.md#resident-dictionary-decoded--november7-1104-eastern).

**2026-11-07 10:57 Eastern — CURRENT LOCALIZATION TEXT:** Single-process Lab2
capture returned Ascended Resurrection, Toggle Ranged Attack and Track Fish as
typed locale1 text candidates in11.406ms; five other requested keys were cache
misses. All consumed-byte/type/provider/process checks passed. Backing dictionary
capture is underway for missing keys; no fallback calls or game input. Passive
world samples still produced no matching duration object. See [receipts and
limits](reference/native-ability-ownership-findings-2026-11-06.md#fast-current-localization-candidates--november7-1057-eastern)
and the [continuation handoff](handoff-2026-11-06-owner-migration.md).

**2026-11-07 10:54 Eastern — DISCOVERY CHECKPOINT:** Actual heap localization
provider fingerprint verified live. The later multi-request cache capture was
withheld after real head/chain changes; no names accepted. A single-process
capture and resident-dictionary byte capture are the next useful experiments.
Lab1 prefix and Lab2 rotating world samples each returned30 observations with
no interesting cast rows and no unavailable units. No duration qualification.
Existing owners and input gates remain intact. See the
[timestamped handoff](handoff-2026-11-06-owner-migration.md).

**2026-11-07 10:47 Eastern — DISCOVERY CHECKPOINT:** Targeted cache lookup,
typed record/full-ID seeds and raw player-map Python helpers passed82 focused
checks including probe checks. Prior live candidate receipts are retained.
Localization dictionary inspection refused a differing runtime provider; static
follow-up found its explicit heap-provider route, awaiting runtime fingerprints.
The passive world-cast sampler is separately published, awaiting bounded live
sampling. No input, owner transition or active-reader replacement. See the
[timestamped handoff](handoff-2026-11-06-owner-migration.md).

**2026-11-07 10:26 Eastern — native ability-record milestone:** The new on-demand sampler produced8 full IDs onLab2 in28.394ms, exactly matching Python and historical API strings. A bracketed Lab1 run produced122/122 typed records and full IDs in39.111ms; map identity/context/raw values were unchanged before/after.43 records passed the code path's nonzero List filter, without claiming learned membership. Existing owners and published workflow bundles were untouched. See [command and evidence](reference/native-ability-ownership-findings-2026-11-06.md#verified-native-record-sampler--november7-1026-eastern). Localization remains separate: the lazy API provider is uninitialized; no names were invented or initialization invoked.

**Durable discovery policy, November7:** Practical results first; refinement is optional later or never. Skip cleanup/refactoring/generalization, broad validation and repeated review unless needed for the next useful observation or a concrete demonstrated failure. Preserve identity/freshness, ownership and STOP/release gates. This is now explicit in `AGENTS.md` and the [development workflow](workflows/development.md#discovery-priority); it governs continuation ahead of older process-heavy instructions.

**Fast native player-map command verified, November7:** `sample_current_native_ability_maps.py --lab lab1|lab2` owns its per-SHA diagnostic-reader cache and fresh identity checks. Live native acquisitions took10.013ms onLab1 (122/0 entries) and17.146ms onLab2 (134/0), with exact key/raw-float/context parity against prior Python captures. Nine focused .NET and four host-validator tests passed; active reader/controller bundles remain unchanged. These are raw player-associated map candidates, not learned/API-cooldown qualification. See [command and receipts](reference/native-cooldown-static-followup-2026-11-06.md#one-process-player-map-sampler--november7).

**Five-hour discovery run active, November7 08:26–13:26 Eastern:** Lab2 accepted cache inventory accounts for all2048 entries (1162 heads+886 chains),380 selector83 rows and379 nonnull records. Exact thread selection, metadata, TLS, wrapper/owner/header/content/process/source checks passed. Two independently captured page phases reduced the cache's guest snapshot calls to7; partial and stale-thread attempts remain unaccepted. 21 of55 historical named ability high-word keys match as cross-build leads, not current names/ownership. Next inspect bounded record/name/type seeds and compare Lab1. See [accepted inventory](reference/native-cooldown-static-followup-2026-11-06.md#accepted-raw-cache-inventory--november-7). Keep practical discovery moving; maintenance remains deferred.

**Cooldown collection selection verified on BOTH labs, November 7:** Correct chain is global3372C18→wrapper→actual owner. Root byte-checked the missing dereference; earlier wrong-owner Lab2/Lab1 trials are superseded. Fresh corrected runs observed TLS index20 on each lab: Lab2 one explicit embedded pointer+25 zero slots (26 threads), Lab1 one+27 (28 threads); all threads on each lab selected their embedded collection. Complete metadata/TEB/TLS/root/header/process checks passed; both cache headers had stride24 and3444 buckets. New `--cooldown-collections` uses a SHA-checked query-only executable and existing native snapshots, preserving guest script policy and owners. See [corrected receipts](reference/native-cooldown-static-followup-2026-11-06.md#corrected-live-selection--november-7). Cache miss/ability/cooldown semantics and restart recovery remain unqualified. No game input, reload, restart or owner transition.

**Passive duration formula found, November 7:** Exact-build vtable RVA0x26AA0E0/slot+8 target0x09D680 returns float32 object+0x18 (`F30F104118C3` independently byte-checked). `durationCandidate` now requires that fingerprint and the producer's child/control/nested-byte guards, rechecks consumed inputs and retains finite raw values without promoting semantic fields. Eleven focused cases passed. The type has not been observed on the live cast path; current captures had null children. Cooldown TLS initializer/cleanup are traced; per-thread selection observation is in progress. See [formula and limits](reference/native-current-cast-candidate.md#type-specific-passive-duration--november-7).

**Discovery resumed, November 7:** Maintenance is deferred following Joey's practical-first correction. `--cast-record` completed on BOTH labs with stable player/entity/component anchors and null child pointers; a follow-up Lab2 capture read unknown raw component DWORD+0x2B8 as0. Static tracing mapped begin/duration/remaining outputs and the guarded selected-child +8 abilityNew key; live cast semantics remain unqualified. `--cooldown-roots` found both candidate roots and selector83 on Lab2. Collection selection uses game-thread TLS, so a fallback-only cache miss cannot prove ability absence. See [cast captures](reference/native-current-cast-candidate.md#first-live-capture--november-7), [cooldown findings](reference/native-cooldown-static-followup-2026-11-06.md#key-provenance-and-candidate-roots--november-7), and [continuation](handoff-2026-11-06-owner-migration.md#discovery-priority--november-7). No game input, bind/reload, restart or owner transition; focused checks only.

**Reader startup readiness P2 fixed offline, November 7:** The launcher now requires a positive before-deadline match on nonce, PID, exact start ticks and build, running status, nested session nonce and enabled expected delivery. Candidate state clears each poll; guest strings use ordinal equality and integer fields reject float/bool coercion. Final game/reader checks and host receipt/copied-snapshot validation precede success. No live launch, input, bind, reload or owner/helper change; ownership, overlap and cleanup gates remain. This is startup identity, not receiver-feed acceptance. See [handoff](handoff-2026-11-06-owner-migration.md#reader-startup-readiness-p2-fixed--november-7) and [startup gate](workflows/live-reader-freshness-observer.md#reader-startup-identity-gate). Two P2 findings remain; staging/cancellation cleanup is next.

**Reader readiness focused verification:** 23 Windows PowerShell-backed and host-launch tests passed and were independently rerun; 109 broader reader/receiver/source-pin/freshness tests passed. The before/after reproduction changes false readiness on wrong nonce, PID, start ticks and build into refusal. Logs and verified source hashes: `artifacts/reader-readiness-fix-20261107/`.

**Practical-results correction:** the user reiterated the existing practical-first policy. The unnecessary full gate was interrupted after relevant focused checks passed; no full-gate PASS is claimed for this fix. Use proportional checks and finish useful milestones promptly.

**Scheduler startup retry P2 fixed offline, November 7:** Ordinary Status now retries only the known COM-nonrunning to validated ScheduledTasks-Running race, with at most three attempts and no sleep. Every attempt reacquires receipt/path/contract checks; Running success requires both fresh PID/GUID observations and legacy checks. Changed receipt, ambiguous ownership, errors, state loss or exhaustion refuse admission. Controller/receiver calls remain one Status subprocess with timeout20. Manager mock, six new consumer regressions, independent review and 241 broader Python tests passed. No live query/start/restart or owner change; verify the prior task-entry rollout separately before live use. See [handoff](handoff-2026-11-06-owner-migration.md#scheduler-startup-retry-p2-fixed--november-7) and [status behavior](reference/native-vm-controls.md#scheduler-startup-status-transition). Three P2 findings remain; reader startup readiness is next.

**Scheduler retry full verification:** 719 .NET tests and 1,880 Python tests run (1,878 passed, two skipped), native/Lua/ownership/format/replay and 1,115 links passed. Evidence: `artifacts/validation/20261107T121429Z-b2b3490f`. The transition regression fails with the old explicit retry error on baseline `7ceabd2` and passes against the fix; all Scheduler operations were mocked. Offline verification does not establish live cold-start acceptance.

**Lab 2 real-world confirmation PASS, November 7:** The optional `inspect_lab2_tool.py --confirm-output` completes two fully independent read-only native/UI observations, pair verification and both image deliveries in one model-facing call. Three complete before/after tasks measured session median 19.784 to 8.062s (59.25% faster), eliminating the 10.652s confirmation-dispatch gap. All12 observations passed the same recovered identity/runtime pins and cleanup; the root reviewed all12 images. A concurrent atomic-receipt source edit correctly blocked an early attempt; guarded recovery restarted only the Lab 2 controller, then both benchmark arms were rebaselined. VM/game/guest unchanged. Full gate:719 .NET,1,874 Python run/two skipped,native/Lua/ownership/format/links. Final postflight ready/disarmed/idle, queue2481 unblocked/unheld. See [real-world report](validation/lab2-realworld-confirmation-2026-11-07.md) and [recipe](workflows/lab2-tool-handoff.md).

**Controller receipt P2 fixed offline, November 7:** Startup now serializes and fsyncs a complete bounded receipt before atomic no-overwrite publication; the host runs only after publication. Safe historical recovery requires strict same-generation exit evidence and positive PID absence, not generic process-unavailable text. Live/uncertain/conflicting/unidentified history remains blocked. Failed unpublished startup composes with healthy successor admission. Independent 59 focused tests and root 222 broader tests passed. No helper restart, ownership transfer or live rollout. **The task-entry runtime pin changes; existing owners require a separately verified per-owner rollout before new-source admission.** See [handoff](handoff-2026-11-06-owner-migration.md#controller-receipt-p2-fixed--november-7) and [receipt behavior](reference/native-vm-controls.md#controller-receipts-and-historical-generations). Four P2 findings remain; Scheduler startup retry is next.

**Controller receipt full verification:** 719 .NET tests and 1,874 Python tests run (1,872 passed, two skipped), native/Lua/ownership/format/replay and 1,096 links passed. Evidence: `artifacts/validation/20261107T120145Z-b08bb659`. The shared-checkout gate includes concurrent Lab 2 tool-wrapper changes; those changes are preserved outside this fix's commit. This is offline verification, not live activation or permission to discard unidentified history.

**Lab 2 ChatGPT/tool handoff fixed, November 7:** The preferred driver runs guarded native/UI inspection and loads its verified image inside one `functions.exec` call, removing the extra model-facing image-dispatch pause. Three before/after trials measured actual session outer span median 9.848 to 4.642s (52.86% faster); underlying VM workflow was not faster. Both fresh task proofs, full inventories and cleanup remain. All baseline identities/runtime hashes passed independent audit. Full gate:719 .NET,1,838 Python run/two skipped, native/Lua/ownership/format/links. Final one-call postflight left Lab 2 ready/disarmed/idle, queue2449 unblocked/unheld; no input/restart/deployment or Lab 1 guest operation. See [report](validation/lab2-tool-handoff-optimization-2026-11-07.md) and [default recipe](workflows/lab2-tool-handoff.md).

**Armed-action preflight P2 fixed, November 7:** Both managed-lab action modes verify the existing controller and reuse its authenticated status for readiness with an existing arm allowed. Ready/connected coordination, healthy held console, sampled empty inputs, no busy action and no recovery remain required; missing/malformed status blocks. No extra status request, recovery, startup, fallback or re-arm. Capture/arm recovery stays disarmed by default, and lease/token/payload/output/final-send/STOP gates remain. No live input or owner/helper change. See [handoff](handoff-2026-11-06-owner-migration.md#armed-action-preflight-p2-fixed--november-7) and [action admission](reference/native-vm-controls.md#action-admission-after-arming). Five P2 findings remain; atomic controller receipt publication is the next separate repair.

**Armed-action focused verification:** 30 client plus 13 guest-readiness tests passed, including six new regression methods; 218 broader control/ownership/console/dependency tests passed. Independent safety review passed 90 related tests. The mocked reproduction allows a ready armed session without recovery while retaining refusal for sampled held inputs. Logs and verified source hashes: `artifacts/armed-action-fix-20261107/`.

**Armed-action full verification:** 719 .NET tests and 1,838 Python tests run (1,836 passed, two skipped), native/Lua/ownership/format/replay and 1,081 links passed. Evidence: `artifacts/validation/20261107T111052Z-99f84920`. The shared-checkout gate includes concurrent Lab 2 tool-wrapper tests; those files and AGENTS/workflow changes are preserved outside this fix's commit. No live action acceptance is claimed.

**Lab 2 duplicate-command requests fixed, November 7:** Three status consolidations are active in the joined native/UI workflow, preserving fresh controller/VM/game/endpoint checks, both task proofs and both late full inventories. Five controlled interleaved before/after pairs measured child median 3.572315 to 3.411390s (4.50% faster), with exact baseline identities and all samples retained; external model/tool latency is unmeasured. Full gate passed: 719 .NET, 1,823 Python run/two skipped, native/Lua/ownership/format/links. Final Lab 2 postflight remained ready/disarmed/idle, queue generation2435 unblocked/unheld. No input/restart/deployment or Lab 1 guest operation. See [report and limits](validation/lab2-command-roundtrip-fixes-2026-11-07.md).

**STOP/release optional-output P2 fixed, November 7:** Cleanup now sends one direct POST before any optional receipt path work. A failed receipt returns a nonzero output error with `requestCompleted: true` and the host result; this does not claim successful release. Transport/host errors leave output untouched. Existing files are preserved, protected-operation output gates remain, and descriptor ownership transfers once. Client suite: 25 tests passed, including 12 new regressions. No live request or owner/helper changes. See [handoff](handoff-2026-11-06-owner-migration.md#stoprelease-optional-output-p2-fixed--november-7) and [client behavior](reference/native-vm-controls.md#stop-and-release-receipt-failures). Six P2 findings remain; default action's armed-guest preflight is the next separate repair.

**STOP/release verification:** Independent safety review and 171 related tests passed. Full gate: 719 .NET tests; 1,815 Python run (1,813 passed, two skipped), native/Lua/ownership/format/replay and 1,070 links. Evidence: `artifacts/validation/20261107T100621Z-3f208918`. A mocked existing-output reproduction changed zero cleanup requests to one for each operation, preserved the old file and retained a negative host result without claiming successful release.

**Lab 2 admission/inventory follow-up, November 7:** Joined read-only native/UI workflow median 3.857463 to 3.584552s (7.07% faster), admission 1.726293 to 1.348548s (21.88%), five before/five after with identical VM/game/controller/guest/receipt/runtime/supervisor pins. One bounded PowerShell interpreter runs both complete fresh task proofs at their original boundaries; no proof reuse. Canonical full inventories remain after an experimental VIX probe could not establish exhaustive callback completion. No input, restart, deployment or Lab 1 guest operation. Independent identity/concurrency review and artifact audit passed; 154 focused tests passed; full gate passed (719 .NET, 1,803 Python run/two skipped, Lua/native/format/links). Final Lab 2 postflight remained ready/disarmed/idle, queue unblocked/unheld. See [measurements and limitations](validation/lab2-admission-inventory-optimization-2026-11-07.md).

**Console replay P1 fixed, November 7:** Exclusive, flushed/fsynced `execution-attempt.json` is now required under the existing console mutex before connection/input, with an in-lock legacy-report recheck and owner-only final publication. Partial markers, unreadable metadata and dangling legacy reports fail closed. Eleven new offline regressions cover failed report writes, concurrent callers, cancellation/release and persistence failures; focused console suite80 PASS, independent source review PASS. No live input or owner/helper changes. See [handoff](handoff-2026-11-06-owner-migration.md#console-replay-p1-fixed--november-7) and [console validation](validation/console-interaction-speed-2026-11-06.md#durable-console-attempt-reservation--november-7). Preserve consumed attempts; a new authorized operation requires fresh preparation/review. Seven P2 findings remain; STOP/release optional-output handling is the next separate repair.

**P1 verification:** 140 related tests passed; full shared-checkout recheck passed 719 .NET tests, 1,803 Python run (1,801 passed, two skipped), native/Lua/ownership/format/replay and 1,057 links. Evidence: `artifacts/validation/20261107T095604Z-d546dc58`. The initial gate encountered two concurrent admission tests mid-edit; the retained recheck passed. Those admission edits are preserved outside the P1 commit.

**Lab 2 investigation audit, November 7:** Three parallel reviewers reproduced the headline performance figures from raw traces and reconciled release, identity/cleanup and validation evidence. [Audit and discrepancies](validation/lab2-latency-report-audit-2026-11-07.md), [handoff](handoff-2026-11-06-owner-migration.md#lab-2-report-audit--november-7). **Material discrepancy:** the03:21:20 acceptance summary copied earlier ready/generation2332 status after controller59400 had stopped/disconnected/exited at03:21:05; it does not prove readiness at its own timestamp. The earlier workflow release passed and shutdown retained no sampled held inputs. Other corrections: Python1,720 run means1,718 passed plus2 skipped; retained gate has1,029 links, while the later1,035 count is uncorroborated. All ten interval runs passed machine checks, with a separate visual-review record only for10 and approximately55s unobserved between checks. Historical source/release acceptance does not transfer to later changes. No live operation or runtime edit; preserve owners and STOP/release gates. The P1 console-attempt fix remains next before further console input.

**Review update, November 7:** One P1 console replay defect and seven P2 reliability findings remain open in runtime 399d463. Fix the durable pre-input attempt claim before further console input. The accepted 511-sample and native-v2 evidence still reconcile. See the review checkpoint in the [handoff](handoff-2026-11-06-owner-migration.md#review-checkpoint--november-7). No runtime source changes were made during review.

**Final recorded checkpoint (2026-11-07T04:52:10.647668Z) - timed goal cleared:** The saved postflight recorded both controllers ready/disarmed/idle, VM identities and queues free/unheld. These are historical observations; reacquire identity before use. The retained JSON does not independently include every source/config/Scheduler/listener proof. Lab1 controller15636/receiver63376, queue5216; Lab2 controller24412/receiver65764, queue2336. Native admission/replay fixes are integrated (`287a5b6`, `a310534`, `399d463`) and a bounded read-only Lab2 run passed cleanup and visual review; native values remain candidates. Latest full gate:716 .NET,1767 Python tests (2 skips), native/Lua/ownership/format and1016 links. No experiment remains running. See [handoff](handoff-2026-11-06-owner-migration.md) and [native validation](validation/lab2-end-to-end-latency-2026-11-06.md#native-admission-and-replay-follow-up).

**2026-11-06 — CURRENT LAB 1 RECEIVER SUSTAINED480 PASS:** [Latest validation](validation/lab1-current-owner-sustained480-2026-11-06.md), [handoff](handoff-2026-11-06-owner-migration.md). After instance-bound helper migration,511 samples passed across480.653s; maximum arrival/capture gaps2.449/2.352s, drift0, unavailable reads0. Independent production full/fast replay passed all511 receipts;20 helper-ownership/idle checks passed across578s. Lab1 controller15636/receiver63376, queue5216; Lab2 controller24412/receiver65764, queue2334. Both ready/disarmed/idle/free at postflight. Bounded reader12424 expired after10:57:53 PM ET; exit, private staging removal/fresh absence and stale-feed refusal were verified; no perpetual/restart/native/movement/Lab2 freshness claim. Running-helper status inspection is optimized (`bb3d95c`): 19 live queries preserved PID/GUID, ordinary means 0.651-0.673s. Advisory console phase timings are integrated (`84fe0fb`). The user cleared the timed goal; no experiment remains running.

**2026-11-06 — LAB 1 SUSTAINED480 PASS:** [Measured validation](validation/lab1-sustained480-2026-11-06.md), [current handoff](handoff-2026-11-06-owner-migration.md). 481.134s,515 samples, max arrival/capture gaps3.058/2.983s (<4.5), drift0; independent ledger/raw-hash replay passed. A failed85s attempt was retained; observer bounded unavailable-poll fix`1802c4b` preserved acceptance gates, and the passing run had zero such polls. Controller restored ready/disarmed with initial cleanup. Reader expired Nov6 9:43:08 PM ET; exit and stale-feed rejection were verified; no restart/native/movement/Lab2 claim. Latest combined gate:716 .NET,1,767 Python (2 skips), Lua/native/ownership/format/1,016 links. The timed goal was subsequently cleared. Instance-bound admission is integrated (`23b78fb`); both labs' new receivers/controllers passed independent ownership and ready/disarmed postflight. The earlier feed interval does not requalify the restarted receivers.

**2026-11-06 — LAB 1 RECEIVER FRESHNESS PASS:** [Validation and limits](validation/lab1-receiver-freshness-2026-11-06.md), [resume handoff](handoff-2026-11-06-owner-migration.md). Fixed-file guest cleanup and independent absence check passed; the previous interactive/Tools discrepancy was resolved for the launcher context. One newly reviewed rebind produced 12 strict advancing receiver samples over 8.935 seconds, same player/epoch. Controller safely released and restored ready/disarmed/idle with current source and initial cleanup verification. Reader expiry is November6 8:49:59 PM Eastern; no persistent or sustained480 claim. No reload/movement/cast/Lab2 input. 89 focused tests passed.

**2026-11-06 — LAB 2 LATENCY IMPROVEMENTS ACTIVE:** [Measured results and rollback](validation/lab2-latency-improvements-2026-11-06.md). Lab 2 cached guest-session startup measured 5.325→0.580 s median; the final authenticated fresh-byte identity route measured 4.299→0.112 s, with unchanged VM/game identity and live mismatch rejection. The host and guest agent were gracefully updated only on Lab 2; final status was ready/disarmed/idle/no sampled held inputs, queue unblocked/unheld. Fresh VM checks, authenticated host VM binding, uncached executable SHA, expected process epoch and controller ownership remain required; active actions reject fresh hashing to preserve STOP responsiveness. VNC console identity routing remains unchanged because it cannot share the persistent host's console mutex. No game input or focus command was issued; no VM/game restart or Lab 1 operation occurred. Full gate passed: 380 portable + 317 Live .NET, 1,630 Python (2 skips), Lua/native/ownership/format and 1,019 links; `artifacts/validation/20261107T012913Z-be52f075`. Live receipts and rollback descriptor are in ignored `artifacts/latency-implementation-20261106/`.

**2026-11-06 — LIVE HELPER MIGRATION:** [Current handoff](handoff-2026-11-06-owner-migration.md). Both receivers and both controllers now run as RR2-managed helpers; Lab 1 controller shutdown was verified and Lab 2 was a new-VM recovery after an unverified prior shutdown. Both controllers independently reached ready/disarmed with supervisor initial cleanup; both receiver feeds lacked packets at last check, so freshness remains unverified. Lab 1 reader launch failed before bind on a private-staging path check; host staging was removed, the code was corrected, and exact guest-config cleanup was rejected by automatic execution policy. Preserve the possible guest private config, resolve cleanup through an allowed route, and do not repeat prior bind/reload. User authorized only a fresh Lab 1 bind for feed verification; no Lab 2 game input.

**2026-11-06 — RR2 HELPER MANAGER:** [Current continuation](handoff-2026-11-06-rr2-helper-manager.md). RR2 owns the helper-task manager and verifies four fixed task contracts; the optional legacy inspection is read-only and does not run Workbridge code. Both existing receivers passed read-only process/ownership preflight; feed freshness was not tested. Existing legacy registrations block new RR2 task startup until a safe explicit handoff. New task activation and controller migration remain unverified; no task, process, VM or game was changed.

**2026-11-06 — OFFLINE CONSOLE AND STANDALONE CONTINUATION:** [Current handoff](handoff-2026-11-06-console-speed-continuation.md) and [console validation](validation/console-interaction-speed-2026-11-06.md). Normal console execution reuses one authenticated guest session while retaining both exact identity checks and reviewed input/release gates; the route saves one `vmrun` child by inspection, with live timing unverified. Explicit RR2/legacy source and marker selection closes implicit legacy defaults in typed inspection and acquisition; unreachable legacy live cached capture was removed, and malformed receiver receipts are handled safely. Receiver/controller task startup still depends on the external Workbridge helper manager; feed freshness and live cross-target acceptance remain unverified. No game input, reload, bind, restart, deployment or push in this work.

Updated: 2026-11-06 (Codex interaction-speed handoff; standalone-first remains main priority).

**CODEX TRANSFER HANDOFF — 2026-11-06:** [Interaction-speed coding assignment and continuation](handoff-2026-11-06-codex-interaction-speed.md). Transfer from clean `codex/modular-foundation` at `4c88a23` into a Codex session attached to the **same Windows `C:\work\riftreader2` checkout**. Timebox 60–90 minutes to measure and simplify the existing guarded console/window workflow using focused offline tests, without any RIFT input or replay of successful `/reloadui`/`/rr2guide bind`. Commit meaningful results and handoff, then resume the priority: standalone RR2 runtime dependency closure. This is a documentation handoff only; no live operation or performance improvement has been performed.

**LATEST RESTART HANDOFF — 2026-11-06, after Lab 1 PASS:** [Read this standalone-first handoff before resuming](handoff-2026-11-06-standalone-lab1-accepted.md). Git code `f034fc4` and validation `e5b103f` were committed locally (30/30 focused tests for live XYZ's RR2R1-only route); the Workbridge tree was clean before this documentation checkpoint. Lab 1's one reviewed `/reloadui` and one `/rr2guide bind` **already succeeded**; Joey's delayed "try again" is **cancelled—do not repeat input**. RR2-owned host receivers were started/reused (Lab 1 PID 13208; Lab 2 PID 49220, historical checkpoint PIDs), but both feeds remain `not-verified` for freshness; Lab 2 and physical loaded-addon acceptance are pending. Priority: finish standalone runtime closure, **not** broad discovery. Source-hashed acceptance and precise gaps are in [Lab 1 validation](validation/self-contained-lab1-live-acceptance-2026-11-06.md).

**2026-11-06 23:55 UTC — LAB 1 SELF-CONTAINED RR2R1 ACCEPTANCE PASS:** The
RR2-owned 0.2.0 addon was verified on disk with `RiftReaderApiProbe` disabled;
one reviewed `/reloadui` visibly loaded the UI and a fresh `/rr2guide bind`
was acknowledged in chat. Its reviewed RR2 reader returned two verified runs
(8+8 snapshots), and strict .NET comparison reported **64/64 advancing RR2R1
pairings** in the 15-second window (sequence 413→431, same player/nonce/epoch).
Python independently inspected Mana 3980/3980 and Power explicitly unavailable.
The Lab 1 controller was restored healthy, disarmed and foreground; no game/VM
restart. This is live API-reference/source acceptance, not native field,
changed-state, 480-second or full-restart qualification. Lab 2 and physical
RIFT live acceptance remain pending. The old XYZ live route now requires RR2R1
under commit `f034fc4` (30/30 tests). See [exact evidence and limits](validation/self-contained-lab1-live-acceptance-2026-11-06.md).

**HISTORICAL 2026-11-06 PRE-RELOAD HANDOFF (SUPERSEDED BY LAB 1 PASS ABOVE):** Joey authorized Lab 1 addon sync, old-probe disable, one reload, binding and acceptance; later requested handoff and stop. Lab 1 backups were hash-verified, the seven RR2 addon files synced and verified, and the old probe manifest was renamed to a verified disabled copy. **At that earlier checkpoint, the reload, bind and acceptance had not yet occurred; all three subsequently succeeded on Lab 1.** Joey wants propagation to Lab 2 for comparable installations; same-account OneDrive propagation is delayed/unverified. See [live acceptance handoff](handoff-2026-11-06-self-contained-live-acceptance.md) for exact receipts, existing authority and resumption boundaries. Do not resume until requested.

**HISTORICAL 2026-11-06 PRE-DEPLOYMENT REFERENCE CHECKPOINT (SUPERSEDED):** Implemented additive nonce-bound RR2R1 in RiftReader2 package 0.2.0; RR2A1/RR2L1 remain unchanged. Current capture, strict .NET/Python inspection and Mana comparison select RR2-owned frames, with historical probe replay retained. Replaced the old-checkout receiver source with an independently implemented RR2 sink and retired the V1 experiment adapter. Release .NET 670 passed; complete Python 1,586 run/two skipped; real Lua 5.1/C#/Python contract and published own-process marker-capture checks passed. Full gate stopped on preexisting whitespace in unchanged historical controller incident note, not a full PASS. Separate review found no blocker. **At that pre-deployment checkpoint the addon and receiver had not changed; Lab 1 acceptance later passed, while receiver feed freshness remains unverified.** See [checks/evidence](validation/self-contained-api-reference-2026-11-06.md) and [consumer audit/removal boundary](reference/self-contained-api-reference.md). Next requires the concrete Lab-1-only addon sync/old-probe disable/reload authorization described there; preserve existing Mana/casting work and index.

**2026-11-06 — CURRENT HANDOFF:** Resume from [Mana and casting-reference handoff](handoff-2026-11-06-mana-casting.md). Stable API/native/UI baseline is recorded; changed-state remains unproven. The offline extractor has three identified review blockers, and the two-run host wrapper is an untested draft. No addon deployment/reload or cast occurred.

**2026-11-06 — MANA VISUAL AND LATENCY FOLLOW-UP:** A guarded foreground screenshot showed Trio’s blue bar `3980/3980 (100%)`, matching the exact-process type-checked native candidate observed 29.3357331s earlier; UI upstream lineage is untraced and this is stable visual corroboration only. Queue STOP/watchdog release verified, no gameplay input. See [visual evidence](validation/native-mana-ui-screenshot-attempt-2026-11-06.md). One reviewed cached-reader typed-reference acquisition returned two verified partial runs in 26.802s wall time without staging the reader; one observation, not a controlled performance benchmark or field qualification. Its evidence is `artifacts/native-current-reference-cached/runs/lab1/cb00f9a0edc24977927cfc928f217df2/`. An independently reviewed fast Mana sampler core is implemented and offline-tested but has NO command registration, host adapter, publication, or live qualification. Current casting readiness remains inaccessible through the existing typed wire; saved ability entries are historical leads only. No changed-state stimulus was performed.

**2026-11-06 — MANA BASELINE AND CHANGED-STATE RESEARCH:** A reviewed no-input Lab1 API-before/native/API-after run passed `stable-baseline-agreement` for player `u035400012FA2D678`, current exact build/process and type `0x072A`: all three values 3980/3980; selected API source advanced +334 sequence; native interval 13:22:55.1815399–13:22:55.4671070Z, API/native gaps 85.342503s and 86.164510s within declared 180s. Independent replay verified all source hashes and identities. See [evidence](validation/native-mana-coordinated-baseline-attempt-2026-11-06.md). This is API-active shared-getter cross-interface agreement, not independent arithmetic, changed-state, passive freshness or restart qualification. Native owner probe now distinguishes coherent mutable cache transitions from stable full-chain ownership, retaining exact value interval and pre/post ownership checks. Vitals /2 adds separate type-checked Mana candidate; focused .NET 35/35, host Python 23/23 and Workbridge combined Python 134/134 passed, no full-gate claim. Changed-state catalog contains potential self-buff Mana leads but no fresh effective target/readiness; do not cast from SavedVariables. Screenshot capture failed closed because Lab1 game was not foreground; system-runtime controller recovery succeeded, no capture or queue lease/action. Next: shorten observation gaps, obtain fresh ability/target readiness by permitted means and independently observe an expressly narrow stimulus; do not silently change foreground or bypass gates.

**2026-11-06 — PARALLEL DISCOVERY RESUME:** Fresh Lab2 RRAPIVAL2 frames advanced for the same player under the current exact process/build; corrected selected-snapshot gap 9.529867s within a declared 15s window (15/20 pairs advanced). A retained native vitals unit key matches that API player in the same process epoch, but captures were ~99 minutes apart: no synchronized field or changed-state qualification. See [reference evidence](validation/native-current-reference-2026-11-06.md) and [identity correlation](reference/native-reference-correlation-2026-11-06.md). Lab1 kind-3 record passed a bracketed live type-0x072A descriptor fingerprint; raw 3980/3980 remains a candidate, not independently semantically qualified. Offline [Mana](reference/native-mana-candidate-2026-11-06.md), [cooldown arithmetic](reference/native-cooldown-arithmetic-candidate.md), [ability ownership](reference/native-ability-owner-followup-2026-11-06.md), and [cast ownership](reference/native-cast-owner-followup-2026-11-06.md) findings remain explicitly unqualified for live semantics. Focused Workbridge run passed 97 tests; reference inspector tests passed 19 .NET and 21 Python. No gameplay input, reload or restart. The Mana descriptor probe passed after VM/tool identity and provenance hardening and independent review; its exact evidence and limits are recorded in the Mana note. Next: finish that review, then same-player short-window comparisons and independently authorized changed-state experiments.

**2026-11-06 — RESUME HANDOFF:** See the concise [native discovery handoff](handoff-2026-11-06-native-discovery.md) for the current candidate evidence, parallel next tasks, exact tool restrictions and validation limitations. No live activity was performed for the handoff.

**2026-11-06 — PARALLEL NATIVE DEVELOPMENT:** Shared exact-build player lookup and `sample-current-vitals` now provide bounded HP/Energy candidates, with original owner anchors and process revalidation. Two no-input live acquisitions passed: Lab2 HP 10635/10635 and Energy 100/100 candidates; Lab1 HP 9010/9010 candidate and Mana kind3 correctly unavailable. Neither is independently semantically/freshness/restart qualified. See [vitals evidence](validation/native-vitals-2026-11-06.md) and [usage](reference/current-native-vitals.md). Shared XYZ/vitals tests 36/36; relevant Python 32/32; elevated review passed. Full gate passed build, 603 .NET tests, formatting, native smoke, Lua and host Python, then failed repository-wide trailing-whitespace check on two pre-existing historical Markdown files; not a full gate pass. Added offline cast topology and ability/cooldown static findings; fixed cooldown baseline and `0x1290458` call target. Next: independent same-player reference and changed-state comparison, Mana kind3 type and cast/cooldown ownership.

**2026-11-06 — PRACTICAL PARALLEL DEVELOPMENT:** Joey corrected the earlier process-heavy sequence. The [discovery roadmap](planning/discovery-roadmap-2026-11-06.md) now assigns independent implementation/research packages instead of global stages. Start useful candidate readers and field investigations concurrently; live qualification limits claims and control use, not unrelated implementation. Use short batch plans, explicit file ownership, focused checks and prompt integration. Elevated review targets consequential architecture/native/control changes; routine fixes use coordinator review. Refine after actual use and keep notes compact. No experiments were executed by this workflow rewrite. Next dispatch the roadmap's independent initial packages.

**2026-11-06 — THREE-TARGET DISCOVERY SCHEDULING:** Joey made both labs plus the physical RIFT install available for complementary discovery and target failover. Prefer the labs for controlled live testing because they are less exposed to user interference; do not assume isolation proves exclusive input. Select primary/alternate targets per batch, classify blockers, and switch eligible targets after bounded recovery rather than stall. Preserve independent identity/source/evidence and existing input authority; no denied-action bypass. See [scheduling workflow](workflows/development.md#three-target-discovery-scheduling). Documentation-only change, no new runtime readiness or automatic failover implementation claimed.

**2026-11-06 09:52 UTC — BOTH-LAB DISCOVERY INVENTORY:** Fresh inventory passed on both labs: 20 checked Sysinternals files each, all cross-lab hashes equal, no metadata errors; 65/62 installed-app records with no cap reached. VMMap, RAMMap, Process Explorer/Monitor, ListDLLs, Handle, Sigcheck, TCPView, Autoruns and ProcDump files present. Lab1-only registry observations include ripgrep/Codex CLI/Notepad++; executable readiness not inferred. Reusable metadata inventory extended; 16 tests and elevated review passed. No diagnostic launches, installs, gameplay input or restarts. See [tool inventory and proposed uses](validation/lab-discovery-tools-2026-11-06.md). Next: fresh independent typed-frame prerequisites and same-unit correlation; tool presence does not qualify native semantics.

**2026-11-06 — LAB2 NATIVE SAMPLER CHECKPOINT:** Fresh game PID9752/start639294897826627677, SHA1935A05C...: 3/3 smoke samples and 30/30 samples at 2,000 ms requested delay completed without movement. The latter spanned **61.0816268 s**, maximum start gap **2.1387307 s**, maximum read **113.7881 ms**; candidate XYZ was unchanged. This is not player-semantic, passive-freshness, changed-state or eight-minute qualification. Host metrics now require two samples for cadence, reject overlapping reads and record acquisition span; focused Python **10/10** and native reader **8/8** passed, with elevated review of the correction. [Evidence and next gates](validation/native-current-sampler-2026-11-06.md). Next assess independent RRAPIVAL2 capture with fresh prerequisites and no bind/input bypass; the subsequent both-lab inventory is recorded above.

**2026-11-06 — TASK-SPECIFIC WORKER STRATEGY:** Updated `AGENTS.md` and [development workflow](workflows/development.md) with Joey's quality/time policy: fast task-specific implementation and focused correction, elevated early architecture and small-batch substantive code review, escalation based on ambiguity/rework, and Terra as a preferred candidate for suitable coding and authorized UI work based on user guidance. Existing live-input ownership and Computer Use restrictions remain in force. Documentation diff/whitespace review only; no runtime qualification, lab operations or application changes. Next project work uses this allocation policy; native changed-state validation remains open.

**2026-11-05 18:56 UTC — ADDON SYNC SIDE-LANE HANDOFF:** The on-demand, LLM-coordinated three-installation workflow is recorded in [the Nov 5 addon-sync handoff](handoff-2026-11-05-addon-sync.md). RiftReader2's six-file addon source matches all three installations. ApiAtlas's nine tested installed files match across physical PC/Lab-1/Lab-2 (27/27 SHA-256); they intentionally remain on the live-checked 0.3.0 release while source 0.4.0-dev.3 awaits live acceptance. No deployment/reload/restart or RRECollector edit. The repo tools, exact receipts and next approvals are in that handoff; this does not change native XYZ sampling status.

**2026-11-05 01:07 UTC — CURRENT-BUILD NATIVE XYZ SAMPLING AUTOMATED, BOTH LABS 30/30, NO PLAYER-MOTION QUALIFICATION:** Added `RiftReader2.Live sample-current-position` (.NET 10 exact SHA1935A05C... module-owner lookup; no obsolete old-game native profile) with PID/start build pin, eight-node entity hash-chain bound, per-sample owner rereads, process identity revalidation, 1–30 no-overwrite samples and candidate-only output. New host `scripts/sample_current_native_xyz.py --lab lab1|lab2 --samples 30 --interval-ms 400` recovers each lab's current guest process, caches verified reader binary by SHA in its own guest, uses VM-specific cached credential checks, and hashes/validates a new host evidence report without any game input. New standalone Release reader SHA **B8A725E6A9CE663C36CB836681ED660261B07FDA4118A0167262E92131B2373E**, 117,159,776 bytes. Lab2 native 30/30 PASS twice: first max read **120.9ms**, start gap **532.3ms**; cached-repeat `guestReaderReused=true`, max read **135.9ms**, gap **544.0ms**, whole operation 28.5s versus initial 92.7s. Lab1 own 30/30 PASS: max read **104.9ms**, start gap **538.7ms**. Both XYZ candidates stationary, no changed-state/semantic or passive-cache freshness claim. Original source report hashes/identities recorded in [native sampler validation](validation/native-current-sampler-2026-11-05.md); workflow/limits in [native sampler reference](reference/current-native-position-sampling.md). .NET Live project **209/209** passed, new host Python tests **8/8**, native manager tests **46/46**. No VM/game restart, RRE/REA modification, binding, memory writes or movement. **Next:** independent same-unit changed-state validation and sustained continuity, but first retain the documented GUI-bind tool restriction and do not infer that short native acquisition restores the nonce-bound 480s Lua observer. RRE/REA remain the first consulted reference when RR2 readings are stale, before choosing recovery actions.

**2026-11-05 00:33 UTC — CURRENT-BUILD NATIVE XYZ CANDIDATES REACQUIRED ON BOTH LABS, NOT YET FRESHLY ADVANCING:** Running `scripts/probe_native_unit_manager.py` **sequentially and read-only** against current SHA1935A05C... successfully re-resolved native player/position components under current process PID/start pins. Lab2 PID11572: cached XYZ **(7181.80078125, 820.8821411132812, 3135.876220703125)** at 00:29:20.741Z, retained report SHA **fbcd466229513439536593edc4bd6147d450bc17fe7fe2b7969f1d0334637ab5**. Lab1 PID1952: cached XYZ **(7399.28515625, 871.7792358398438, 3034.239013671875)** at 00:30:59.783Z, report SHA **5436246ac9595d645e3330f2f93a411f360a97e3b2282f827b71b8cfe890be66**. Both reported status complete, position/health component index 34/6 and stable owner/XYZ anchors within each probe; direct native-probe tests **46/46 passed**. Neither probe required an addon binding, controller input, VM/game restart, or source edits; **neither proves passive cache freshness, independent Lua identity, changed-state semantics, complete-game restart durability or a continuous stream.** Old `sample-position` profile SHA7C356C9D... is incompatible with current game SHA1935A05C...; do not use old root RVA. Full [native XYZ reacquisition report](validation/current-native-xyz-reacquisition-2026-11-05.md). Next: optimize bounded current-build native sampling/changed-state verification or requalify addon through a permitted reviewed input route, without bypassing prior tool safety restrictions. RRE/REA remain read-only reference for stale-data investigations.

**2026-11-05 00:24 UTC — ARCHIVED LAB2 FAILURE REANALYZED: FAST TELEMETRY DID ADVANCE; MOVEMENT STOPPED ON 12S BUDGET:** Recovered original failed Workbridge job `rr2-lab2-postreload-reviewed-w1d-movement-run-20261101-02`: real exception was `MovementHalted: elapsed-budget` at `movement_controller.py:229` inside `record_feedback` after the second verified W pulse and post-action receipt, **not** a `freshness-timeout` exception. Examined eight preserved receipts and independently replayed both full and candidate-region validation: whole-process Lua seq4878 repeated/expired, but fast-scoped seq4883→4884→4888→4890 remained independently fresh and valid, including after the second pulse. Arm receipt ~22:27:46.768Z, first W completed ~22:27:54.569Z, second W completed ~22:27:57.162Z, last post-action receipt ~22:27:58.736Z. Earlier handoff's 'addon stopped publishing' inference is **not established**; prioritize reducing/diagnosing pre-action full-anchor readiness delay within unchanged 12s movement limit, not changing Lua or loosening freshness. Offline Python `movement_feedback.py` now requires **2500ms full-source headroom** and strictly advancing selected addon sequence/clock before reusing action readiness; associated tests first failed on original, then passed. **Caveat:** archived ready-3 selected fast seq4884, so this hardening is not a demonstrated fix for the actual elapsed-budget failure. Focused 30 feedback +43 movement runner +3 acceptance +14 strict observer tests passed. Full Python suite attempted 1268 but 2 optional Lua tests could not import missing `lupa`, 2 skipped: **not a full-suite PASS**. No RIFT input/VM restart/reader bind occurred in this forensic pass. Previous November 4 nonce expired, and live XYZ remains unqualified. Full source-specific [Lab2 fast/full forensics](validation/lab2-fast-vs-full-forensics-2026-11-05.md); RRE/REA remain read-only evidence references before considering stale-data remedies.

**2026-11-05 00:03 UTC — LAB2 AUTOMATED NONCE BIND STOPPED AT TOOL APPROVAL, CONTROLLER RESTORED:** User explicitly authorized hands-off automation. Lab2 current-nonce reader PID12140/source SHA6ABD9686... delivered advancing outer observations but remained unbound. Exclusive managed controller PID61772 was gracefully stopped after zero-holder/zero-active-queue proof; the resulting queue `blocked=1` was expected maintenance quarantine. Global Python3.14 lacks `vncdotool`; recovered the existing VNC+Pillow virtual environment without installing anything. Fresh screenshot revealed a OneDrive flyout, which was dismissed by one exact titlebar focus click (120,8) under single console mutex; screenshot afterward showed unobstructed RIFT. Existing screenshot-reviewed `/rr2guide` helper successfully opened an empty focused in-game chat entry, released keys, and preserved game/VM identity. Exact `/rr2guide rebind lab2 49d2cb83b3ba4d21b14bf3e32d67f128` was separately prepared and visually reviewed, but **tool safety checks rejected execution before invocation**: **NO BIND COMMAND WAS SENT**. Managed Lab2 controller and guest agent subsequently restarted/reconnected through the existing owner flow. At **00:03:29 UTC** host confirmed connected/ready/disarmed/no held keys, queue `blocked=0`, no holder or pending requests, game foreground PID11572. Receiver latest outer **758** current nonce, but **`bindingStatus=unbound`, `freshnessStatus=unavailable`, `matching-challenge-not-found`; no XYZ/freshness qualification**. Reader expires naturally 00:12:24 UTC; never reuse old nonce. Next needs a properly permitted GUI bind on a newly qualified reader, then fresh advancement and strict 480s observation, not an unapproved alternate input route. Full [automatic bind attempt report](validation/lab2-automatic-bind-attempt-2026-11-04.md). No VM reboot, RIFT restart, addon sync, movement or RRE/REA writes.

**2026-11-04 23:45 UTC — LAB2 FRESH READER TRANSPORT RESTORED; ADDON NONCE STILL UNBOUND:** Read-only inspection found managed receiver PID23264 (Lab1) and PID37376 (Lab2) healthy but stored observations stale: Lab1 last Oct31 (reader-terminated/unbound, old PID8164); Lab2 last Nov1 (reader-terminated/unbound, old PID7012). Reviewed the relevant RRE stale SavedVariables trap and REA-Lab1 source/session freshness notes **before** further action; neither provides current RR2 telemetry. Guest process identity check found only `control-agent` mode (Lab1 PID8160, Lab2 PID1912), no telemetry reader. Lab2 controller/game gate remained ready/disarmed/foreground, current game PID11572/start639293038821710082/SHA1935A05C... Reused same-SHA published reader `6ABD9686...` via existing no-input bounded launcher, job `rr2_fresh_20261104_launch_reader_lab2_v1` **PASS exit0**: reader PID12140/start639294325445802193, nonce `49d2cb83b3ba4d21b14bf3e32d67f128`, expiry **2026-11-05T00:12:24Z**, no game input/agent stop, VM stable. New host receiver outer sequence advanced **37→39**, then reached 95, matching nonce and game PID; **addon remains unbound**, `matching-challenge-not-found`, `freshness=unavailable`, no current player XYZ. Four focused Python suites passed **56/56**; one test discovery pattern matched no tests and is not included. User-facing next required game-side reviewed/manual command: `/rr2guide rebind lab2 49d2cb83b3ba4d21b14bf3e32d67f128` before expiry; no `/reloadui`, no movement until a fresh bound source and strict 480s observation independently pass. **Do not reuse after expiry.** See [freshness recovery checkpoint](validation/lab2-freshness-recovery-2026-11-04.md). RRE/REA are source references before potential fixes, not live transport substitutes. No RRE/REA source changes.

**2026-11-04 RUNTIME RECONCILIATION — BOTH LAB CONTROLLERS READY, LIVE READER STILL UNQUALIFIED:** Cross-checked current Git/workbridge, all three installed RR2 addons, guest RIFT identities and controller status. Git baseline `ec132754` clean before this documentation change; Workbridge `0.16.4-dev` reports 36 command/coordination slots (not AI agents); Python 3.14.6 and pinned .NET SDK `10.0.302` present. Physical/guest RIFT executables all retain exact SHA `1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`. Addon `check --target all` passed with no mismatches. Lab1 game now PID1952/new Nov4 epoch and Lab2 PID11572/new Nov3 epoch. Lab1 host initially waited disconnected with console reservation held and no guest agent; guarded on-demand Lab1 agent recovery `rr2_recon_safe_recover_lab1_20261104` passed, with follow-up both controllers authenticated **connected/ready/disarmed/idle/no sampled keys**, supervisors running. Lab1 RIFT **not foreground**; Lab2 foreground. No VM/game restart, addon deployment/reload or game input occurred. The Nov1 reader nonces/calibration are historical: **no current fresh nonce/addon bind/advancing player telemetry or goal arrival is qualified**, and Lab2's previous addon-sequence stall remains unsolved. Preserve other projects' dirty work. Full reconciliation details and safe next gates: [runtime reconciliation](validation/runtime-reconciliation-2026-11-04.md). **Next:** analyze existing reader/addon freshness failure offline, reestablish current live reader/receiver identity and bound source when needed, then one newly reviewed controlled experiment; do not reuse stale process pins or move Lab1 foreground silently.

**2026-11-01 22:30 UTC — LAB2 LIVE CONTROL AND EMPIRICAL FORWARD CALIBRATION PROVEN; GOAL ARRIVAL STILL BLOCKED:** After a probable addon/UI reload invalidated the previous nonce (operator/cause unproven), a newly launched same-hash reader **PID5056/start639291671292094121/nonce `52af03cf57ae40d0af45edfa75ede7e3`**, expires 22:58:49.209Z, was exclusively rebound under separately reviewed console input and pinned in `artifacts/dual-method-live-reader-20261101-01/lab2-postreload-reader-2157/root-source-pin.json`. The strict no-input observer `rr2-lab2-postreload-strict480-observer-20261101-01` **PASSED exit0** over 480.698s/473 accepted samples, maximum acceptance gap 3.061921s and capture gap 2.956113s, stable Lab2 game PID7012/start639290507554340644/SHA1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8, stable player/epoch and no planar drift; summary SHA256 `76fdebfa97afb045a59b78ccc5983951ddcc0ac2dc7936275bdbe99a849e56c7`. A fresh screenshot-reviewed exclusive **A 100ms turn** `rr2-lab2-postreload-reviewed100ms-turn-run-20261101-01` **PASSED**: key down/up inserted, released, stable XYZ, `turn-input-completed`, heading **not** independently proven. Separately reviewed **W 150ms 1D calibration** `rr2-lab2-postreload-reviewed-w150-calibration-run-20261101-01` **PASSED** at 22:24:58 UTC: independent feedback from (7151.989746,827.989990,3166.149902) to (7152.449707,828.199951,3167.229980), **1.173939 horizontal units / +0.209961 vertical**, `calibrated`, delivery and release verified; profile `artifacts/dual-method-live-reader-20261101-01/lab2-postreload-reader-2157/reviewed-calibration-w-02-result/result.json`. Earlier S/W calibration prepares produced **no action** because review was deferred or preview formatting failed. The first 1D 1.5×-displacement goal lease expired before review; no action sent. The fresh reviewed second goal `rr2-lab2-postreload-reviewed-w1d-movement-run-20261101-02` did deliver/release **two W pulses (150ms, 89ms)** at 22:27:54/57, but **FAILED `elapsed-budget`** in its 12-second controller window and **did not prove arrival**; raw receiver outer sequence advanced 1594→1600 while addon candidate sequence **stalled at 4878**, became `freshness-timeout`/expired, and final position is unqualified. Forced STOP/final status shows ready, disarmed, no held keys, no recovery. Do not reuse the calibration endpoint or claim goal arrival until fresh advancing addon feedback and current XYZ are confirmed. **Next:** diagnose intermittent addon publication stall/reader scan latency under read-only checks; improve bounded feedback/reader resiliency offline, establish new live freshness as needed, and only then retry a separately reviewed bounded goal. All successful actions were through the managed exclusive controller/queue, without memory writes or bypassing expiry/freshness gates.

**2026-11-01 21:51 UTC — LAB2 FRESHNESS QUALIFIED; FIRST REVIEWED TURN STILL FAILS CLOSED:** Current Lab2 RIFT PID7012/start639290507554340644/SHA1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8 and reader PID9148/start639291633796439201/nonce `0ab0d98cdbdc41fba08b9698956e5792` (expires 21:56:19 UTC) were independently pinned/bound. The first strict480 observer failed after 252.66s/251 samples on Win32 299 and stale anchor; the second `rr2-lab2-postadapter-strict480-observer-20261101-02` **PASSED exit0**: 480.519s, 495 accepted samples, maximum acceptance gap 3.060s and capture gap 2.923s (<4.5s), stable identity, no observed planar drift. Evidence `artifacts/dual-method-live-reader-20261101-01/lab2-postadapter-reader-2055/strict480-observer-02/summary.json` SHA256 `0c4c64c9d2ad81a05f2b4c1dd7236ada1373574e86a73a3d5687030b0d231cac`; this is observer-side no-input qualification only. The managed controller was reconnected/ready/disarmed and Lab2 queue free/unblocked. A reviewed 100ms `A` turn was prepared four times; 01/02 review leases expired and were reclaimed, 03 reached `/api/arm` but its 45s capture had expired, 04 had a valid fresh screenshot and lease but **failed before arm on `live-receipt-not-fresh` / `movement-feedback-timeout`**. At 21:48:31 the receiver reported `unbound`, full scan complete with zero matching candidates and `fastObservation=null`; capture04 also visibly contains newly timestamped addon startup messages, suggesting an intervening UI reload (cause not established). **No turn/movement key was sent**. Queue cleanup confirmed request04 `failed`, resource generation2229 unblocked/holder-null, controller at 21:49:54 ready/disarmed/no keys/recovery. Capture metadata+image pin commit `7f080ef` and final reviewed arm ID pin commit `a306438` passed 53 focused tests, 20 managed host regressions and diff check. **Next:** investigate reload/freshness ownership, wait for current reader to expire before launching a new exact nonce (launcher forbids overlap), perform separately reviewed addon bind under an exclusive stopped-controller console handoff, requalify 480s, and promptly run one new screenshot-reviewed bounded turn only if every live gate still passes. A bounded 4KiB Win32-299 retry improvement is being evaluated offline; do not transfer qualification across reloads, reader nonces or game epochs.

**2026-11-01 21:06 UTC — ACTOR/RENDER MATRIX COMPOSITION REPLAY (OFFLINE ONLY):** Pure `scripts/probe_native_unit_manager.py::actor_render_pose_candidates` now accepts six bounded saved float32 position/actor/model/offset/render fragments, explicitly gates normal vs alternate render branch, composes row-major actor×model 3×3 and secondary-position XYZ + both actor offset triplets, and exposes matrix/XYZ error and finite/orthonormal/determinant diagnostics. It does **not** resolve pointers, read the process, infer verified character facing, or qualify freshness/restart. Four new synthetic cases reject reversed noncommuting rotations, malformed/nonfinite fields, and unsafe render-branch use; **46/46** native-unit Python tests PASS (`rr2-actor-render-native-tests-20261101-01`), `git diff --check` PASS (`rr2-actor-render-diff-check-20261101-01`), both exit0. The Lab2 controller remains intentionally stopped (`--no-auto-start status` returned WinError10061), no new reader nonce or live input. **Next:** commit this offline milestone, then reconcile the exclusive console handoff and managed generation before any fresh 480s observer or reviewed turn.

**2026-11-01 21:00 UTC — NON-STARTING LAB2 CONTROLLER STATUS CHECK:** Exact `scripts/control_client.py --config artifacts/control-fleet-live/lab2/host.json --no-auto-start status` ran through Workbridge job `rr2-lab2-controller-no-autostart-status-20261101-01` and failed exit1 with `transport-error / WinError 10061` (loopback controller endpoint actively refused connection). This is **expected while the controller remains deliberately stopped**, and confirms no current authenticated Lab2 host endpoint was available to inspect. `--no-auto-start` explicitly prevented on-demand helper startup; no controller/VM/game input, memory writes, restarts or queue resets. The canonical `AccessQueue.status()` itself uses a transactional expiry/quarantine sweep, so it was **not** invoked as a purportedly pure-read queue check. Do not call the normal auto-starting control CLI while the console handoff/queue quarantine is unresolved. The new strict owned-task adapter and observer are offline-verified only. Next safe live phase needs an explicit one-owner console-handoff close/reconciliation, on-demand managed controller/guest check, fresh Lab2 reader nonce/UI rebind and independently validated 480-second no-input observation; only then review one bounded stationary turn under the final protected lease.

**2026-11-01 20:58 UTC — MANAGED-GENERATION ADMISSION HARDENED (OFFLINE ONLY):** The targeted queue dispatch change `cf58306` prevents movement `acquire()` from granting a foreign lab's lease; rejected own requests are cancelled by the runner (`dfefca0`). Separate queued-cleanup pagination/identity fix `5da16d9` and managed-controller adapter `7ecba5b` were committed through the shared Workbridge journal with matching offline tests. New strict `scripts/managed_controller_receipt.py` now verifies **exactly one current UUID task generation**, non-stale process PID/start/image, exact nine authoritative `ensure_controller.RUNTIME_FILES` hashes, config/queue, controller task receipt schema and duplicate-key rejection, no exit/failure/stop request, and the real Workbridge **owned scheduled-task registration** (no implicit startup); `ManagedPinnedHost` and the plan writer call this at admission/reopen, while per-action checks remain bounded and additionally reject missing source hashes or stop requests. Runner still pins live operator-listener PID, VM, hostInstance/connection, supervisor, guest instance/target and exact receipt SHA. **20/20 managed runner tests** (`rr2-managed-strict-glue-owned-deny-tests-20261101-01`), **12/12 strict receipt tests** (`rr2-strict-managed-helper-final-tests-20261101-01`), **41/41 movement** (`rr2-strict-managed-movement-regression-20261101-01`), and **11/11 queue-runner** (`rr2-strict-managed-queue-regression-20261101-01`) PASS offline, plus targeted queue's **45/45** (`rr2-targeted-dispatch-queue-tests-20261101-01`). These tests do not establish an authorized or usable live controller: current reader nonce expired at 19:32 UTC, managed controller/source epochs have not been reverified after source changes, and no fresh 480-second observation or reviewed live action was run. No VM/game input, memory writes, restarts or unsafe approval bypass. **Next:** commit this hardening, perform read-only on-demand managed host/queue/STOP preflight, renew and separately bind an exact fresh reader, run strict observer, then independently review one bounded stationary turn only after all live gates pass.

**2026-11-01 20:35 UTC — DURABLE STRICT480 OBSERVER ADDED (OFFLINE ONLY):** New `scripts/observe_live_reader_freshness.py`, `tests/test_observe_live_reader_freshness.py` and [runbook](workflows/live-reader-freshness-observer.md) implement a reusable no-input-side observer for an exact new reader/game/receiver nonce. It enforces ≥480 observer seconds, strictly advancing validated raw receipt and addon clock/sequence, both <4.5s observer acceptance and capture-time gaps, ≤0.05 planar drift, stable player/epoch, ≥45s reader expiry margin even after final receipt processing, evidence JSONL+SHA/raw receipts and fail-closed summary. **14/14 focused offline tests PASS** (`rr2-observer-dual-gap-corrected-focused-tests-20261101-01`), plus **27/27 movement-feedback** (`rr2-observer-feedback-regression-20261101-01`) and **6/6 source-pin** (`rr2-observer-source-pin-regression-20261101-01`) regressions, all exit0. The earlier queue pagination and exact-grant fix was committed as `a03628e` following approval preflight commit `468e796`. **No live strict480 was run for the latest reader**: its nonce expired at 19:32 UTC; past PASS cannot transfer. No VM/game input, memory write or controller restart. Current blocker before any reviewed live turn is the managed-generation controller adapter and final-send lease guard; global `queue.dispatch()` can select another lab's request despite the exact-own-grant check, so treat the runner as offline-only pending targeted dispatch/lease reconciliation. Next: commit observer milestone, then implement/test managed adapter; only then safely renew/rebind a fresh reader and qualify it from scratch.

**2026-11-01 20:18 UTC — QUEUE PAGINATION AND EXACT-GRANT PRECHECK REPAIRED (OFFLINE ONLY):** Workbridge app permission was already **Allow all actions**; coordinator-owned small write, patch and commit tools worked without a new prompt (preflight commit `468e796`), unlike earlier stalled worker mutations. `scripts/run_movement_session.py::acquire` now scans up to 1,000 queue pages with advancing cursor, same-resource queued/active/cleanup detection, resource-row stability, exact own-grant token check and `queue.check`. **7/7 new pagination tests** and **41/41 existing movement-session tests** PASS via Workbridge jobs `rr2-queue-pagination-focused-tests-20261101-01` and `rr2-run-movement-regression-tests-20261101-01`, both exit0. This does **not** implement the current managed controller adapter, validate final send admission, or establish live movement readiness. New Lab2 reader nonce `9f9be25447634905883ead4af119713e` expired 19:32 UTC without its own strict 480s qualification; previous reader's PASS is nontransferable. No VM/game input, memory writes or controller restart during this milestone. **Next:** commit this focused code/test change; then implement managed-generation adapter and durable observer, launch/rebind a fresh reader and run strict480 before any reviewed turn.

**2026-11-01 18:45 UTC — ACTIVE HANDOFF CHECKPOINT; NEW LAB2 READER FRESH, STRICT480/ADAPTER PENDING:** On-demand new reader launch job `rr2-20261101-1831-lab2-renewed-reader-02` **PASS exit0**: Lab2 reader **PID1228/start639291547247093923**, nonce **`9f9be25447634905883ead4af119713e`**, instance `f573179e-0cb2-46b3-8be0-447266604c7d`, reader SHA `6ABD9686858F806E58FC0B181F004EA829129F2A03AA9FE0E72446333FBBFB2E`, expires **2026-11-01 19:32:04.7093923 UTC**. Game remains PID7012/start639290507554340644/SHA `1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`; VM PID20020/start134379227430799559/logEpoch2026-10-31T12:19:03.105Z; receiver PID37376/start639290626470054030, instance `b7a900720fb14ee3b51811f9214bc3e3` at 192.168.56.1:49923. Preflight found **zero overlapping readers**, scan complete, no launcher input. Under the one exclusive stopped-controller console handoff, fresh reviewed open-chat and exact `/rr2guide rebind lab2 9f9be25447634905883ead4af119713e` execution **completed**, keys released, game/VM unchanged; after-screen visibly states **`RiftReader2: Rebound lab2; waiting for the new reader.`** Receiver independently reported **current-nonce full bound/fresh/selected** and **fast bound-scoped/fresh-scoped** at 18:34:06Z. New exact live source pin `artifacts/dual-method-live-reader-20261101-01/lab2-new-reader-1831/root-source-pin.json`, SHA `b7af3e10502bcc7b9161485e11897e8d2949d5275a208321e66793ec28f568f7`, builder job `rr2-20261101-1837-lab2-newreader-root-sourcepin-01` PASS. The **strict 480s** triple-advancing no-input observer is prepared, but as of this checkpoint no Workbridge job has been admitted for request `rr2-lab2-newreader-strict480-observer-20261101-01` (UNKNOWN_JOB); do **not** claim it passed or launch a reviewed turn. This new reader has enough time remaining; reconcile the pending observer tool admission using the **same** request ID and exact in-memory script, require full 480s+45s expiry preflight and signed/raw receipt ledger. During observer send NO gameplay input. Controller remains intentionally stopped and queue quarantine must be reconciled by a **fresh managed host startup only after console handoff**; `control_client status` auto-starts unless `--no-auto-start`. Runner still only supports stale legacy host-plan receipt; managed adapter/queue pagination/lease cleanup requires source edits plus offline negatives, with previous source mutation calls unjournaled/approval possibly hidden. No movement, cast, combat, injection, memory writes or unsafe input. Durable max-worker policy `fe8550a` in AGENTS.md; exact native owner triad `6386855`, actor/world row-major matrix `4b413bc`. Continue six complementary worker slots, but one live input owner. **Next:** (1) admit strict480 observer for this nonce and record PASS/FAIL; (2) preflight/apply and test managed adapter only through authorized Workbridge mutation journal, repair lease cleanup and global queue pagination; (3) on observer completion, reconcile managed host/disarmed/queue, then fresh UI review and at most one 100ms A/D stationary turn only if every gate passes; (4) update this handoff with exact outcomes. Earlier Lab2 480.057s PASS belongs exclusively to expired PID7044 nonce, not this new reader.

**2026-11-01 18:22 UTC — RENEWED LAB2 READER BOUND/FRESH; EIGHT-MINUTE REQUALIFICATION STILL BLOCKED:** The independently launched same-hash .NET reader PID7976/start639291508110952674, nonce `3f4eab0a737749e083456c163072f18c`, exact binary SHA `6ABD9686858F806E58FC0B181F004EA829129F2A03AA9FE0E72446333FBBFB2E`, expires **18:26:51.095 UTC**. Under sole exclusive console control, approved and screenshot-reviewed UI steps completed: `/reloadui`, hide both addon panels, open empty chat, then exact `/rr2guide bind lab2 3f4eab0a737749e083456c163072f18c` (execution `artifacts/dual-method-live-reader-20261101-01/lab2-bind-renewed-reader-refresh-02/execution.json`), with `inputSent=true`, `releaseSucceeded=true`, unchanged VM/game PID/start/SHA. The after-screen visibly says **`RiftReader2: Bound lab2; manual feedback only.`** At **18:19:46 UTC** the separate host receiver latest receipt showed current nonce, full scan **complete** (3,044,069,376 bytes), nine matching copies/one distinct payload, `selected/bound/fresh`, player `u035400012DFEB5BC`, addon epoch1 and advancing sequence. Console preparation briefly stalled before server admission; an initial bind review had a 312-character note versus the 256-character safety limit and was rejected **before input**; the later fresh-capture short-note review passed. The renewed reader was bound too late for a fresh **480s + 45s expiry-margin** window; the earlier 480.057s PASS belongs solely to the expired PID7044 nonce and is NOT inherited. Controller remains in a deliberate stopped/quarantined console handoff until explicitly reconciled; **no game movement, combat, cast or native memory write** occurred. A future reader nonce needs independently reviewed `/rr2guide rebind lab2 NEW_NONCE` with new source pin/strict window, or reviewed reload fallback if rebind fails closed. Managed controller adapter remains unimplemented because Workbridge source edits did not reach the mutation journal; never bypass approval, queue or freshness gates.

**2026-11-01 17:13 UTC — LAB2 480s FRESHNESS QUALIFIED; MOVEMENT ADAPTER PENDING:** Fresh .NET 10 Live reader passed **201/201** tests and used the exact Lab2 game PID7012/start639290507554340644/SHA1935A05C9DB6B1695884E24600F5C20A4BE8. The strict no-input observer (job `rr2-dual-method-lab2-strict480-observer-03-20261101`) passed **480.057s, 684 accepted simultaneous strictly advancing outer/addon samples, max gap 4.21128s (<4.5s), zero planar drift, stable player/epoch**; evidence `artifacts/dual-method-live-reader-20261101-01/lab2-strict480-evidence-03/summary.json` SHA256 `aa73ce1a9db19da6791769f95a17cf9319cc47313028345e4ab2c67d17249438`. This proves observer-side no-input qualification, not absence of other external input. The reader nonce `1ad131c6236043efa65ba8e1687e2f95` expired 16:14:53 UTC; **never reuse this reader/nonce or its expired source pin for a live turn.** Console handoff was recovered and disarmed; game input remains **blocked** because legacy `scripts/run_movement_session.py` consumes a stale `PinnedHost` plan incompatible with current managed controller generation. Build and offline-test a narrowly scoped managed-controller adapter with exact per-generation identity/queue validation, then relaunch/qualify fresh reader and review console before any finite ~100ms A/D turn. Prior Workbridge source-write/patch attempts hung; repo was clean at this checkpoint. Static native matrices and HP/Energy are still candidates, not changed-state-qualified.

**2026-11-01 14:40 UTC — DUAL-METHOD POLICY DURABLE; STATIC TARGET BRANCHES AND LIVE SOURCE PREFLIGHT:** The research policy is saved in tracked `AGENTS.md` by commit `86395ab`: combine exact-build offline disassembly with reviewed, finite, authorized live state-change experiments; never infer blanket no-input, and never bypass epoch/freshness/lease/STOP guards. The first native transform parser and HUD HP hardening were committed as `dfa41b2` (146/146 tests). An independent adversarial review found nonfinite secondary XYZ acceptance and missing cached-XYZ input-stability reporting; both were repaired and committed as `56a8ade` (**147/147 focused tests PASS**, job `rr2-native-transform-nonfinite-and-stability-regression-20261101-01`; diff check PASS). Exact-build static follow-up decoded `player.target` getter `0x5ECCA0`: direct fallback key `QWORD(QWORD(healthComponent+0x40)+0x20)`, conditional selection-component references at `+0x280/+0x288`, `+0x290/+0x298`, and eligible `+0x2A0`. Its helpers mutate internal caches/reference counts: **never call the getter inside a passive sampler**. The getter's canonical owner, branch behavior and target changes remain unverified; see [coordinate/native map](reference/native-current-coordinate-code-map.md). Independent addon parity preflight `scripts/addon_sync.py check --target all` **PASS** (job `rr2-dual-method-lab2-preflight-addon-check-all-20261101-01`, PC/Lab1/Lab2 all clean) and `verify --target all` **PASS** (job `rr2-dual-method-lab2-preflight-addon-verify-all-20261101-01`, all three clean). **No gameplay input, reader deployment, nonce rebind or matrix-facing promotion at this checkpoint.** Next: publish repaired current reader, launch exact Lab2 reader, reviewed nonce bind, strict fresh 480s test, then one exclusive ~100ms turn + native/visual before/after if all guards pass.

**2026-11-01 14:30 UTC — SIX-TRACK EXECUTABLE RESEARCH + FRESH LAB2 NATIVE ORIENTATION CANDIDATE:** Joey's durable **dual-method static + controlled-live research** decision is committed in AGENTS.md (86395ab); no blanket no-input assumption. Six independent read-only specialist tracks and the coordinator reused the **full-file SHA-verified** exact-build saved PE (60,493,640 bytes; Workbridge SHA job rr2-exe-research-saved-copy-sha-20261101-01, exit0) and retained native snapshots. New static code facts: 0x612960 computes a 3×3 matrix from a quaternion, cached in the player-owned position component at +0x60/+0x94; a deeper resolved source stores the 36-byte matrix at +0xD4 followed by XYZ at +0xF8; conditional cached fallback means passive freshness remains unresolved. Cooldown 0x5A9440 iterates resolved 32-bit IDs and queries context timer floats via 0x5A7450; module roots 0x33624C8/0x3372C18 are identified, but conditional resolver ownership remains unknown. The native unit-parser's target is a dotted suffix; player.target reaches getter 0x5ECCA0, not yet decoded. [Coordinate/matrix source map](reference/native-current-coordinate-code-map.md), [HP/Energy/ability map](reference/native-current-client-code-map.md).

The existing native probe now reports **candidate-only dual 3×3 transforms** with an independent final reread of the 112 transform/XYZ bytes; the guarded HP screenshot helper rejects malformed numeric HP evidence. **146/146 focused Python tests PASS**, Workbridge rr2-exe-dual-method-native-transform-and-hp-tests-20261101-01 exit0, and git diff --check exit0. Three prior byte-exact native reports replayed structurally with first/second matrix angles Lab1 3.465055°/3.464628°, Lab2 32.810855°/32.810213°. **Fresh authorized Lab2** read-only probe rr2-exe-research-lab2-fresh-position-matrix-20261101-01 passed exit0: PID7012/start639290507554340644/exact SHA/player ID, observed 14:29:38.891UTC, final bytes stable, XYZ 7153.2227/825.9457/3162.8586, matrices **32.810855°/32.810213°**. Evidence artifacts/native-unit-manager/lab2/e97e390b580a4974be17113c579feef7/review.json SHA256 0C7257676FECA8D3F13500CA4465624418D0008C5E8FA35D015DF6597CE4FC27. **These are unchanged structural rotation candidates, NOT verified body facing, changed state, passive freshness or full-restart durability. No turn/input was sent.** Next dual-method experiment: establish a fresh current-epoch Lab2 reader/feedback source, then a reviewed, exclusive 100ms A/D stationary turn with native-before/after and independent visual check. Lab1's historical 480s FAIL and prior-epoch Lab2 source pin remain blocking for live movement; never bypass input gates.

**2026-11-01 13:49 UTC — SECOND LAB2 SAME-PROCESS VISUAL BASELINE PAIRS NATIVE HP AND TYPE-CHECKED ENERGY WITH HUD:** One combined, bounded pure-read `rr2-resume-lab2-fresh-typed-hp-energy-20261101-01` job passed exit0: exact PID7012/start/SHA, HP type `0x2C2`/revision66/66 and candidate **10,635/10,635**, kind4 Energy type `0x072B`/revision64/64 and native float32 candidate **100/100**. A fresh screenshot-only protected lease `rr2-resume-lab2-hp-energy-screenshot-20261101-01` passed exit0 with independent watchdog release; original BMP HUD was visually reviewed and again showed green **10,635/10,635** and purple **100/100**. HP screenshot skew **70.32s**, Energy skew **48.26s**. Exact hashes/timestamps in [Lab2 native HP/Energy ↔ HUD validation](validation/native-hp-screenshot-lab2-2026-11-01.md). **Both values stayed unchanged and the purple HUD label does not prove resource type on its own**: no advancing readings, tight synchronization, passive freshness, restart qualification, game input or writes. Lab1 480s historical FAIL remains unchanged.

**2026-11-01 13:44 UTC — FIRST SAME-PROCESS NATIVE HP ↔ INDEPENDENT HUD VISUAL MATCH ON LAB2:** On-demand controller+guest preflight reused a healthy, idle/disarmed Lab2 (job `rr2-resume-lab2-guest-agent-preflight-20261101-01`, exit0). New exact-build, type-`0x2C2`, stable native HP probe `rr2-resume-lab2-fresh-typed-hp-20261101-01` (exit0) observed **10,635/10,635** at 13:37:46.5355685UTC, PID7012/start639290507554340644/current SHA. The committed guarded screenshot helper `rr2-resume-lab2-hp-screenshot-20261101-01` (exit0) captured a separately rendered, foreground RIFT HUD at 13:38:33.036UTC, exactly matching PID/start/SHA; its green bar visibly reads **10,635/10,635 (100%)** for Bolinao [AFK], level43, and purple resource bar visibly reads **100/100 (100%)**. The screenshot lease completed with explicit STOP and independent watchdog release attestation; no gameplay input. Evidence SHA paths, visual review and limits in [Lab2 native HP/HUD validation](validation/native-hp-screenshot-lab2-2026-11-01.md). **This is one unchanged baseline, ~46.50s between sources, NOT advancing HP/Energy, passive freshness, atomic comparison, restart acceptance or Lab1 480s requalification.** Native HP remains candidate-only. The Lab1 historical FAIL is unchanged.

**2026-11-01 13:34 UTC — LAB2 HP SCREENSHOT HELPER OFFLINE-VERIFIED, LIVE CAPTURE NOT YET RUN:** The new opt-in `scripts/capture_lab_hp_screenshot.py` and `tests/test_capture_lab_hp_screenshot.py` provide an exact-build/native-HP-type/pinned-PID-and-start, read-only screenshot-only queue lease. It confirms game foreground and disarmed controller/guest, uses on-demand guest-agent prerequisites, validates exact grant/epoch and captured target, issues STOP, and waits for independent watchdog queue-cleanup attestation; no arm/action or game input. Six independent read-only specialist reviews found and motivated fixes to (1) require STOP `stopped=true` **and** `recoveryRequired=false`, (2) reject only **same-lab** pending queue work, leaving independent Lab1 work unconstrained, and (3) check 300s native-review freshness again immediately before/after capture. **104/104 offline Python tests PASS**, Workbridge job `rr2-hp-screenshot-integration-offline-tests-20261101-01`, exit 0 (screenshot+access-queue+watchdog+client); 11 screenshot-specific tests included, with negative STOP/queue/freshness scenarios. No live screenshot, process-memory read, controller or VM/game action occurred during this checkpoint. Existing Lab2 typed HP at 06:35 UTC is **expired** under the 300-second gate: next prepare/reuse Lab2 dependencies, perform a new authorized type-checked read-only HP probe, then promptly execute the guarded screenshot-only lease and inspect game UI without treating static equality as live HP qualification. Native Energy 100/100 remains an unqualified candidate; historic Lab1 480s freshness FAIL remains unresolved and its source fix is not deployed or requalified.

**2026-11-01 06:56 UTC — NATIVE ENERGY CURRENT-VALUE ARITHMETIC RECONSTRUCTED AND REPLAYED OFFLINE:** Exact installed PE getter `0x133F2C0..0x133F3A6` was extracted (`rr2-approved-energy-current-getter-pe-offline-20261101-01`, exit0) and independently fully disassembled; record base+0x20, max+0x24, rate+0x28, revision+0x34, wrapper clock+0x1C, game-clock global+0x33DC2B0 drive the signed32/float32 calculation. Native mismatch path **writes** cached revision/clock; pure-read `calculate_energy` rejects mismatches and dangerous signed-conversion/overflow domains, preserves each SSE float32 MULSS round and clamp order, and is gated on live Energy type `0x072B` and end-of-probe anchor stability. **38/38 synthetic native tests PASS**, `rr2-energy-calculator-38-focused-tests-20261101-01` exit0; independent disassembly audit found no material ordinary-domain defect and precision/boolean guards were incorporated. Saved SHA-verified read-only replay `rr2-offline-typed-energy-native-formula-replay-20261101-01` exit0 against the earlier **06:49:42 UTC** authorized Lab2 type-checked record computed elapsed217.1171875s, truncated rate adjustment -4342, **candidate current/max Energy 100/100**. No new live game read was needed for replay; this remains **unqualified** without time-aligned independent UI/API samples and distinct value changes. Detailed [source/evidence](reference/native-current-client-code-map.md). No controller screenshot, deployment, game input/writes or restart. Historic Lab1 long-run FAIL unchanged.

**2026-11-01 06:51 UTC — LAB2 ENERGY TYPE GUARD PROVEN IN EXACT PE AND PASSED LIVE, CURRENT ENERGY STILL UNQUALIFIED:** Starting from the earlier authorized kind4 Energy record vtable RVA `0x2D19498`, serialized exact-exe static jobs `rr2-approved-lab2-energy-vtable-getter-static-20261101-01`, `rr2-approved-lab2-energy-descriptor-initializer-static-20261101-01`, `rr2-approved-lab2-energy-type-getter-static-20261101-01` and `rr2-approved-lab2-energy-type-helper-static-20261101-01` (all exit0) prove descriptor getter `0x231BEB0` → initializer `0x232FDC0` → global `0x35AEB80` → descriptor vtable `0x2D1D420` → type getter `0x233E9B0` → helper `0x23354F0` with seed `0x2239C5`, yielding `(0x2DD59D90 ^ 0x9ABB)&0xFFFF = 0x072B`, exactly Energy's resolver type. Added pure-read kind4-only runtime metadata checks and fail-closed tests (**34/34 native Python tests**, `rr2-new-energy-type-guard-offline-tests-20261101-01`, exit0; no mana-type guess). Fresh **authorized Lab2** native probe `rr2-approved-lab2-typed-energy-20261101-01` passed exit0 at06:50UTC, same PID7012/start639290507554340644/installed SHA/playerID, Energy type `0x072B`, exact vtable/descriptor slot matches and post-read anchor rechecks, revisions **59/59**, raw base/max100/100, rate2000, type-checked raw candidate **NOT current-energy reading**. Evidence `artifacts/native-unit-manager/lab2/cb89bea7ed9e4d6a9d029d65b5a446b6/review.json`, SHA256 `CF1103CBFF83C4C0C3C1CDA6A0684C74581DD7AC283EF0776C06AF1B3F31B7DE`. [Exact source/type proof and all current status limits](reference/native-current-client-code-map.md). No new input, controller/screenshots, addon deploy, game write or restart. Next: native Energy time arithmetic and read-only UI correlation; fresh Lab2 screenshot-only lease helper is being developed/tested separately. Historical Lab1 480s FAIL still in force.

**2026-11-01 06:39 UTC — FIRST LAB2 TYPE-CHECKED HP CANDIDATE AND RAW ENERGY EVIDENCE; CONTROLLER SCREENSHOT STILL PENDING:** Joey explicitly authorized live **Lab2** access after the earlier approval rejection. The existing bounded, SHA/PID/start-pinned native guest reader ran twice without game input or memory writes: `rr2-approved-lab2-typed-hp-20261101-01` (exit0, completed06:35:43UTC) and `rr2-approved-lab2-untyped-resource-20261101-01` (exit0, completed06:37:12UTC). Both captured the **same client epoch** PID7012/start639290507554340644/build `1935A05C...4BE8` and native player key `u035400012DFEB5BC`, rechecked ownership and mutable inputs. First **type-checked HP record** matched the exact vtable/descriptor/type chain `0x2C2`, revision74/74, max/base 10635, and ordinary-case calculated **10,635/10,635 HP candidate**; its timestamp is06:35:29UTC. Second captured resource **kind4 Energy**, raw base/max **100/100**, rate2000, revision56/56, vtable RVA `0x2D19498`/candidate descriptor getter `0x231BEB0`, but the expected `0x072B` record-type fingerprint is **not proven**, so current Energy is NOT published. The two session snapshots are sequential, not atomic. Exact review paths and SHA256 hashes in [native code map](reference/native-current-client-code-map.md). The earlier Bolinao screenshot independently depicts 10,635HP but is not time-synchronized. A protected screenshot-only lease/cleanup helper and exact-PE resource fingerprint are being developed/reviewed; **no new controller capture or real-time API comparison yet**, no Lab1 typed capture, no restart/480s acceptance. The cooldown marshaller's current-build formulas for begin `T-D`, duration `D`, elapsed/remaining `T-gameClock` were independently recovered from saved native instructions and added to that code map; value-owning runtime pointers remain unknown.

**2026-11-01 04:41 UTC — DOWNSTREAM NATIVE COOLDOWN SOURCE TRACED OFFLINE, STILL NO LIVE ABILITY POINTER:** Fresh exact-SHA installed PE extractions `rr2-serialized-native-cooldown-and-cost-producers-20261101-01`, `rr2-serialized-cooldown-producer-expanded-code-20261101-01` and `rr2-serialized-native-cooldown-downstream-producers-20261101-01` establish that cooldown float producer **`0x5A5E40` spans three adjacent compiler unwind segments** and follows handle/native-manager/reference code. Its eligibility helper `0x1353620` checks expected ability-like child type **0x078A** from an object `+0x5F0` vector; downstream `0x5A6F20` walks another reference path and `0x5A9440` computes the secondary float through branch-dependent logic. Another related helper `0x5526F0` reuses current module selector **`0x2F57850`** for a health component, but the selector match alone does **not** prove cooldown/HP data sharing. The Energy cost getter `0x49F000` reads a different selector and conditionally consults kind-4 resource state. These functions mutate flags, output buffers or reference counts; no native helper was invoked. Updated [current native code map](reference/native-current-client-code-map.md) records call RVAs, source jobs and all unqualified ownership boundaries. **No live game/VM/controller operation, process-memory read, addon change, deploy, screenshots or 480-second tests.** Lab2 live validation still requires approval; native resource record types remain unproven.

**2026-11-01 04:38 UTC — PE FUNCTION-BOUNDARY TOOL HARDENED; NATIVE OWNER HYPOTHESES NARROWED:** Independent review identified malformed unwind/image entries that could have been falsely marked unique by the optional `--function-bounds` scanner. It now rejects invalid or overlapping virtual/raw PE sections, out-of-image/non-executable function spans, unmapped unwind targets and directory padding outside mapped virtual data; its byte-pattern instruction hits are explicitly `instructionBoundaryVerified=false`. The exact installed RIFT SHA again passes with **303,143 verified unwind entries and 12/12 unique candidate ranges**, with separate machine-code disassembly corroborating the 12 known field assignments (`rr2-serialized-current-ability-strict-pdata-reproduction-20261101-01`). **47/47 combined Python scanner/native resource tests PASS** (`rr2-offline-strict-pdata-native-gate-tests-20261101-01`), including malicious PE and speculative REX-prefix cases. Additional native analysis narrows cost-child vector to **unverified stack owner `[RSP+0x58] + 0x6D0`**, cooldown value producer to `0x5A5E40(RSI,R12D)` and castbar state to producer-filled stack locals; these function ranges may be compiler funclets rather than distinct owners. A bounded 103-leaf static search over `0x20F0000..0x20F6000` correctly matched HP type **0x02C2** but found no candidate for mana/energy **0x072A/0x072B** in that window; **inconclusive**, with resource type proof still pending (`rr2-serialized-resource-type-leaf-candidate-scan-20261101-02`). [Exact-build native map](reference/native-current-client-code-map.md) preserves evidence and next trace. **No live VM/game/controller operation, live process-memory read, screenshot, addon change, deployment or 480s reliability test.** Earlier live Lab2 typed-HP approval rejection remains respected.

**2026-11-01 04:30 UTC — ABILITY/COST/CASTBAR SOURCE-FUNCTION GROUPS AND REUSABLE OFFLINE .PDATA GATE:** Extended the exact-SHA, read-only `scripts/find_native_api_xrefs.py` with opt-in `--function-bounds` (strict PE32+ exception-directory bounds, explicit ambiguous/missing matches, no claim of live pointers). The installed executable's **303,143** unwind-function entries place all **12/12** distinctive field-name references in one unambiguous enclosing range: `idNew` in `0x995E5A..0x9962A6`; five cooldown fields in `0x996548..0x996639`; all Power/Mana/Energy cost references, including **both** `costMana` assignments, in `0x99664D..0x996E11`; two `uninterruptible` castbar references in **separate** `0x9B8347..0x9B84E2` and `0x9B84F0..0x9B88CD` functions. Native cost enumeration checks distinct type codes **0x1E29/0x1E2A/0x1E2C**, not the player resource's type `0x072A/0x072B`. An HP vtable pre-slot sanity read found a code pointer, **not** a usable RTTI Complete Object Locator shortcut; full resource record fingerprints remain pending. The native raw collector now timestamps unsupported kinds and explicitly fails on HP/resource record pointer alias. **42/42 combined Python native resource/scanner tests PASS** (`rr2-offline-pdata-and-resource-regression-tests-20261101-01`); installed PE reproduction PASS (`rr2-serialized-current-ability-pdata-reproduction-20261101-01`). See [native current client code map](reference/native-current-client-code-map.md). No live memory reads, game/VM/controller operations, addon changes or restart/480s qualification. Live Lab2 HP remains blocked by the declined approval.

**2026-11-01 04:24 UTC — CURRENT-BUILD NATIVE RESOURCES TRACED; OPT-IN UNTYPED COLLECTOR AND DEFENSIVE FRESHNESS GATE TESTED OFFLINE:** Exact installed PE SHA `1935A05C...` static disassembly confirms health component `+0x38` holds the resource wrapper and `+0x40 -> owner+0x168` selects kind **3 Mana/Charge** (resolver expected type **0x072A**) or kind **4 Energy** (resolver expected type **0x072B**). Corrected native **ManaMax getter to `0x133E050`** from the earlier mislabeled `0x133DE60`; EnergyMax is `0x133E450`. The current-build ability/cooldown/cost/castbar Lua-field builder xrefs are mapped but their native value-owning pointers are not verified. Added `scripts/probe_native_unit_manager.py --resource-record`: optional, SHA/PID/start-pinned, read-only raw candidate snapshots with resource kind, wrapper, reference, descriptor-getter candidate and later anchor rechecks. Until distinct record type fingerprints are established, **no current or max mana/energy is calculated or presented as trusted**, and other resource kinds are not-applicable. **31/31 Python native-probe synthetic tests PASS** (`rr2-offline-native-resource-candidate-tests-20261101-01`); separate **63/63 Python receipt/source-pin/receiver-dependency contract tests PASS** (`rr2-offline-reader-receipt-py-contracts-20261101-01`). Strengthened `FastObservationSession` to reject `Completed=true`/non-`complete` full scans as freshness anchors or renewals, and added synthetic partial-status and PID-reuse/start-time regressions; **201/201 .NET10 Windows Debug tests PASS** (`rr2-offline-fullscan-defensive-gate-dotnet-tests-20261101-01`). Detailed [resource/ability code map and probe contract](reference/native-current-client-code-map.md) retain RVAs, source job IDs, and qualification limits. **No game/VM operation, controller input or startup, live process-memory read, screenshot, addon edit, live deploy, or 480-second requalification occurred.** The previously declined live Lab2 typed-HP action remains stopped pending approval; old Lab1 sustained-freshness failure remains a FAIL despite the offline patch.

**2026-11-01 04:09 UTC — FAST→FULL READER FRESHNESS HANDOFF PATCHED OFFLINE; 200/200 .NET TESTS PASS:** Root independently confirmed with a specialist code review that the scoped fast tracker advanced while the full tracker stayed dormant, so the old 10s anchor turnover could trigger the existing 5s `observation-gap-requires-warmup` and reset a new private tracker. The source-only fix in `FastObservationSession.cs` / `Program.cs` snapshots a genuinely Fresh scoped continuity ticket before a full scan, promotes it **only after** the *new, completed, uniquely selected full-scan frame* advances matching PID/start/SHA/nonce/player/epoch/clock/sequence within the original gap/skew checks, then uses the same validated tracker for outgoing and saved full reports. A scoped sample completing after anchor expiry is withheld and cannot advance continuity; its mixed candidate IDs/hashes are cleared. Original **10s anchor, 5s freshness and 4.5s movement gate are unchanged**. Five new focused regression cases plus existing tests passed **200/200** in `rr2-offline-fresh-renewal-dotnet-tests-20261101-02` (exit0, net10.0-windows, Debug); no blocking defect found in independent read-only review. Retained source XREF job `rr2-static-api-text-xrefs-20261031-a` independently verifies current-build `energyMax` and `chargeMax` assignment RVAs **0x9BA204 / 0x9BA188**, not their player-owned resource data pointers. Historical ability cast/cooldown sample remains API-only and its source-build SHA unrecorded. Detailed [freshness repair/remaining gate](validation/lab1-fast-region-sustained-failure-2026-10-30.md) and [native resource xref map](reference/native-current-client-code-map.md) are updated. **This code is not deployed or live-validated**; old Lab1 480s FAIL remains in force. Native Lab2 typed-HP read still awaits approval following the earlier declined live tool call. No VM/game/controller input, service change, addon edit or new native live read in this checkpoint.

**October 31 ~22:03 EDT — GUARDED NATIVE HP TYPE/CALCULATION IMPLEMENTED; LIVE VALIDATION PAUSED AT APPROVAL:** Exact-SHA static tracing resolved the health record's virtual metadata path to accepted type `0x2C2` without executing game functions. `probe_native_unit_manager.py --health-record` now checks all four type fingerprints, captures the native clock, rejects revision/input inconsistency and computes only bounded ordinary-value HP candidates; **25 focused tests passed**, exit0 (`rr2-serialized-native-typed-health-tests-20261101-01`). Independent read-only review found no blocking defect. The earlier **Lab1 raw record** completed at 21:38:12EDT with base/max candidates **14830/14830**, matching revision9 and stable bracketed inputs, but it predates the type/clock checks and remains untyped—not a fresh qualified HP result. **No Lab2 health record or typed two-lab HP result is available yet.** The proposed typed Lab2 live command was rejected at the tool approval step and was not retried or bypassed; screenshot comparison remains unperformed. Updated [native health map](reference/native-current-client-code-map.md) preserves the exact type trace, raw-evidence hashes, test job and resumption boundary. Screenshot audit: reuse current-identity capture/queue primitives, not the old XYZ-profile guard; normal capture entrypoint supplies on-demand dependencies and watchdog cleanup must complete. Await approval for serial read-only Lab2/Lab1 runs and protected screenshots; no game input/restart, process-memory writes, addon edits or controller actions were performed by this continuation. Existing Lab1 sustained freshness failure is still unresolved.

**October 31 ~21:33 EDT / November 1 01:33 UTC — NATIVE SELF-KEY → PLAYER ENTITY → HP/POSITION COMPONENT LOOKUP PASSES BOTH LIVE LABS:** Exact-SHA static tracing resolved `player` through `module+0x33623E0 -> system+0x360`, decoded bare `u`+16-hex IDs via `_strtoui64`, and reconstructed the manager's tagged full-key hash lookup under `module+0x33624A8 -> manager+0x50`. New `scripts/probe_native_unit_manager.py` reuses the installed SHA-pinned native reader and fresh VM-specific cached-credential/identity workflow; fifteen focused synthetic tests pass. Both independently inspected current process epochs passed bounded native reads and end-of-run rechecks of every lookup path/ownership anchor. **Lab1** PID8164/start639290507142219120: native self ID `u035400012FA2D207`, entity `0x23D7D333610`, cached XYZ `(7415.63671875,863.5847778320312,2928.161376953125)` at 01:30:58UTC. **Lab2** PID7012/start639290507554340644: native self ID `u035400012DFEB5BC`, entity `0x2186DD41C10`, cached XYZ `(7153.22265625,825.9457397460938,3162.858642578125)` at 01:32:41UTC. Dynamic metadata indexes position34/health6 selected distinct component slots6/15 in both. These are **current-process native ownership candidates**, not qualified passive-fresh/restart-safe telemetry; IDs match prior records, not a newly sampled independent Lua reference. No addon query, controller start, game input, process-memory write, or game/VM restart. Exact evidence paths, raw request/report hashes, static source jobs and tests are in [native coordinate map](reference/native-current-coordinate-code-map.md); health wrapper path in [native health map](reference/native-current-client-code-map.md). New independent code review also identified a repeatable fast-anchor renewal/warming gap in the addon-backed reader (10s anchor; dormant full tracker plus reset scoped tracker); this is a concrete logic finding, **not yet a fixed or requalified 480s gate**. Next: type-check the selected HP record through pure reads, verify native/API values without circular cache refresh, repair/test freshness handoff, and qualify a full game restart.

**October 31 ~21:15 EDT — CURRENT-BUILD MODULE-ROOTED UNIT MANAGER LOOKUP CODE + BOTH-LAB HISTORICAL MEMORY CORROBORATION:** Serial read-only exact-SHA extraction of current `Inspect.Unit.Detail` located how it obtains the unit entity: native `+0x4A4750` retrieves a lazily initialized singleton from **module+0x33624A8**, `+0x69FFD0` performs a handle-keyed lookup under manager `+0x50`, then entity component metadata at **module+0x2F588A0** selects an entry from the unit's `+0x78` component table; that position component holds cached XYZ at `+0x48/+0x4C/+0x50` and refreshes via `+0x6996C0`. Exact retained main `.data` snapshots from both labs (~21:27 UTC, October 31, **not current live state**) independently read manager pointers **Lab1 `0x23D3FAB0D50` / Lab2 `0x21839E50EA0`** and selector index **34** in each, with full snapshot and chunk SHA checks. This establishes a **current-build native manager-to-XYZ lookup code path** and historical memory corroboration, but NOT the correct player handle, live player entity address, independently advancing coordinate source, or restart-safe locator. No old-build root was reused; no game, VM, controller, addon or process-memory mutation. Detailed code RVAs, snapshot PID/start, source hashes and follow-up gates are in [native coordinate map](reference/native-current-coordinate-code-map.md). Next: resolve the player unit handle through manager lookup, compare current-epoch native/typed-Lua XYZ independently in both labs, repair Lab1 480s freshness, and requalify after a full game restart.

**October 31 ~21:08 EDT — CURRENT-BUILD XYZ OBJECT OFFSETS AND HUNDREDTH QUANTIZATION VERIFIED OFFLINE:** After the parallel Windows PE-extraction requests stalled, serializing heavy Workbridge jobs returned precise read-only, exact-SHA current EXE bytes and independent objdump disassembly. Native `Inspect.Unit.Detail` accessor `+0x698460` first calls `+0x6996C0` and then returns `object+0x48`; the three float32 coordinates are `object+0x48/+0x4C/+0x50`. Adjacent `+0x6983F0` returns auxiliary `object+0x60`. The `+0x6996C0` routine actually compares and refreshes XYZ cache fields from an upstream entity source (`+0x612EE0` and on an alternate branch `+0x612B50`); direct passive reads of these offsets may be stale without refresh. Lua conversion helper `+0xA0E890` multiplies input by 100, calls a signed integer-rounding routine `+0x129C0F0`, then scales by float32 ~0.01; ordinary finite coordinates are therefore hundredth-quantized. A nearby XORPS sign mask applies to a **different supplemental stack value**, not XYZ. These are verified **object-relative code offsets**, still not a live current-build player-owner pointer or module-rooted locator, and do not repair Lab1 freshness. Retained exact-SHA passed jobs `rr2-single-serialized-helper-20261031-01`, `rr2-serialized-transform-constants-20261031-01`, `rr2-serialized-native-xyz-accessor-20261031-01`, `rr2-serialized-native-xyz-refresh-full-20261031-01`; detailed offsets/limits in [native coordinate code map](reference/native-current-coordinate-code-map.md). Updated AGENTS.md tool-concurrency policy after ~1,000-second multi-worker terminal stalls; causal explanation unproven. Next: trace upstream entity/player owner, recheck native value freshness in both labs under current PID/start/build, independently verify changed-state and full game restart. No game/VM/process/addon/controller mutations.

**October 31 ~21:00 EDT — PARALLEL CURRENT-BUILD NATIVE CODE RESEARCH, REPRODUCIBLE XREF TOOL AND FALSE-POSITIVE GUARD:** Six worker slots investigated current RIFT native XYZ code ownership/float conversion, alternate field consumers, HP/resource overlap, old API semantics and two-lab validation. The SHA-gated, read-only `scripts/find_native_api_xrefs.py` reproduced exact `Inspect.Unit.Detail` `coordX/Y/Z` native code references against installed SHA `1935A05C...`; all five synthetic PE tests and the installed-PE reproduction passed. The unit-associated getter at RVA `0x698460` yields a pointer consumed as three 32-bit lanes; **its player-owned module-rooted data address remains unqualified**. Strong-looking `pitch/roll/yaw` references near alternate XYZ code clusters may instead be **dimension item** rotations: original `Inspect.Dimension.Layout.Detail` exposes precisely those fields for placed items, not units. Treat that API-key collision as a negative control, not a native facing discovery. The independent gate audit reaffirms Lab1's 480s FAIL (298 not-fresh observations, 180 duplicates; worst 7.565s vs 4.5s requirement); no old-build XYZ profile, input or controller action is authorized by this research. Existing inspect/map/snapshot/search/compare/follow-pointer tools suffice for candidate validation once ownership is traced. New documentation and scanner commits `99e1867`, `6ada86f`, `d5a9cc4`; details in [native current coordinate code map](reference/native-current-coordinate-code-map.md). Next: finish exact-build owner/function decompilation, compare against advancing independent typed-Lua coords, diagnose freshness, qualify both labs after a full game restart. No RIFT/VM/process/addon modification during this offline research.

**October 31 ~20:45 EDT — CURRENT-BUILD NATIVE XYZ CODE ACCESS DISCOVERED (DATA OWNER UNQUALIFIED):** Read-only SHA-pinned PE scan found unique `coordX/Y/Z` literal RVAs `0x26D1FC4/0x26D1FCC/0x26D1FD4`, their `Inspect.Unit.Detail` code assignments at `0x9BA9C8/0x9BA9F7/0x9BAA23`, and a common native component accessor at RVA `0x698460`. Offline disassembly confirmed that accessor's returned pointer is read as three adjacent 32-bit lanes (first 8 bytes into XMM6, third from `+0x08`) then each lane is processed by helper `+0xA0E890` before Lua X/Y/Z assignment. This is a genuine **current-build code path**, not a qualified live player pointer or stable module-root locator. More code references and next tests are in [native coordinate code map](reference/native-current-coordinate-code-map.md); independent current-epoch two-lab/changed-state and restart validation remains required. No VM/game/addon/process or controller action was taken.

**October 31 ~19:35 EDT — CURRENT-BUILD FULL-EXE OFFLINE HEALTH DECOMPILATION; LIVE HP STILL UNQUALIFIED:** Verified the complete 60,493,640-byte RIFT PE64 with SHA `1935A05C...`, imported it into a new ignored Ghidra project and decompiled the current Health/HealthMax getters plus their ref-counted resolver/release helpers. HealthMax returns resolved component `+0x50`; Health computes from `+0x48/+0x50/+0x60/+0x68/+0x6C/+0x70` and calls a second arithmetic leaf RVA `0x133B150`. The resolver validates type-like `0x2C2`; the full path is not yet a player-owned module-rooted address, nor does it qualify live HP. See [current native code map](reference/native-current-client-code-map.md) and ignored exact Ghidra output. Bounded HP machine-code slices were independently disassembled in cloud; **the entire EXE was not uploaded**. Old-build XYZ pointer remains unqualified on current SHA; trace `coordX/Y/Z` string xrefs and use established native-first read-only validation. No game/VM/process/addon edits.

**October 31 ~17:34 EDT — TWO-LAB MAIN-IMAGE CAPTURE COMPLETE; HP STILL UNQUALIFIED:** The new scripts/capture_native_image_roots.py reused map-native/snapshot-native and pinned the exact game PID/start/SHA plus native-reader binary SHA. Both labs captured all 6,903,392 bytes of the committed/readable, non-guard MEM_IMAGE .data section: Lab1 43 mapping ranges, Lab2 41, zero excluded bytes, 1,686/1,686 successful 4 KiB reads each. Verified ignored evidence: artifacts/native-module-roots/lab1/31698603c86a445b8736a2435caf6a92/ (snapshot SHA256 8A42DF19375EBF6B139B61244C4B08909A9D986C67F7B5940BA7818D6EA10E91) and lab2/6adb062aee0843c98c7ea804cb2c86cb/ (SHA256 74651FA7937E7DB12CBCBC3E4605B2B795285F47E034386D4B139CB8A5F654C9). The existing CLI find-pointers searched one hop (max field offset 2048) for all 12 old HP-shaped targets, with no truncated index: Lab1 0/2 target matches, Lab2 two roots for 1/10 targets at RVAs 0x3363BF8 (+0x688) and 0x3364DE8 (+0x588). A live exact-epoch follow-pointer re-resolved both Lab2 roots, but their terminal first int32 was now 365256408, not HP 10635; this rejects promotion as a stable current-health source, and ownership/deeper heaps remain unproven. Direct VNC screenshots were denied by the correctly held controller mutex; the protected controller capture API demanded a navigation lease and was not bypassed. Both controllers are connected, ready and disarmed; Lab1's sampled desktopInputsDown included mouse-left, while Lab2 was empty. No game input, process writes, addon edits, queue reset or VM/game restart. Six focused image scope tests passed at first capture; continue with a fresh independently reviewed XYZ/HP/resource source and changed-state ownership, not another static HP guess.

**October 31 ~15:32 EDT — WRITABLE RIFT IMAGE SECTION MAPPED ON BOTH LABS; EXISTING POINTER ENGINE REUSED:** New `scripts/plan_native_module_scopes.py` performs read-only, exact-PID/start/SHA-gated PE header inspection (four offline tests passed), with sanitized guest error evidence and no game-process memory access. Both clients share executable SHA `1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`, image size **63,164,416 bytes**, and one writable main-executable section **`.data` RVA `0x2F56000`, virtual size 6,903,392 bytes (raw file size 4,242,432), flags `0xC0000040`**. ASLR differs: Lab1 module `0x7FF7698E0000`, writable section `0x7FF76C836000`; Lab2 module `0x7FF678A10000`, section `0x7FF67B966000`. SHA-verified JSON evidence under ignored `artifacts/native-module-scopes/lab1/9c73ccdb1f9245ac8ae13bd330f5f803/` (SHA256 `784C43F4CB1C159E81CBD015C885C54C403B851C177AD5FC18F0325E2C56D8E3`) and `lab2/a791ec9f85e4442b83578ed9afa5be9b/` (SHA256 `83FC49BF10D2FFEC08FCB12985DEF3BC3232AE9466C150B2E01D969A72814688`). Crucial code discovery: `MemoryDiscovery.FindPointerChains` and CLI `find-pointers` **already support 64-bit module-rooted candidate pointer chains** on retained snapshots; do not build a redundant scanner. Next stage is to intersect this PE scope with actually readable `MEM_IMAGE` regions and capture bounded source bytes with existing native snapshot support before the offline pointer search. No live player-owned pointer, native HP or movement has yet been qualified.

**October 31 ~15:22 EDT — EXTENDED NATIVE HP CONTEXT + PASSIVE SOURCES CHECKED; LUA/UI CACHE SUSPECT, COMBAT LOG OFF:** The reread helper now supports bounded 0–1024-byte context padding and exact source-validated candidate-address selection (ten focused tests passed). With 256 bytes before/512 after the old 100-byte contexts, **2/2** remaining Lab-1 layouts and **10/14** Lab-2 layouts still matched; **no** known player unit ID appeared in tested LE/BE 64-bit, ASCII or UTF-16 encodings. Nearby printable strings include UI markup/SEQ, LibString, MessageViewer and zone text, so the surviving triplets are **UI/cache-suspect**, not proven game-engine health. Exact-epoch evidence: `artifacts/native-current-health/lab1/reread-a87cc6712c3a45c4895988bf2643ffc8/` and `lab2/reread-4464a17683054904bcd8b8414b33db6c/`. Four online research workers (two rounds) independently mapped historic native-memory precedent, RIFT identity/health semantics, passive combat-log events and module-rooted reverse-pointer techniques; sources and cautions are in [research notes](planning/native-telemetry-online-research-2026-10-31.md). New `scripts/inventory_passive_rift_sources.py` checked current game identity and both labs' nine expected + two configured document paths: only `Rift.cfg` was found in each. Both configs say `LogCombatConsole=False`, `CombatLogFileFlushInterval=0.500000`, `DocumentsDirectory=C:/Users/mrkoo/OneDrive/Documents/RIFT`; **no existing CombatLog.txt** or standalone telara.db at checked locations. Four inventory tests passed. Logging was **not** enabled; no Lua edits, game input, config writes, addon binding, process-memory writes or restart. Next: fresh independent XYZ vector seed and narrow writable-module-root pointer scopes; exact owner and changed-state evidence still missing.

**October 31 ~15:12 EDT — NATIVE HP CANDIDATE PERSISTENCE CHECKED IN BOTH LIVE LABS (NO PLAYER FIELD PROMOTED):** Added `scripts/reread_current_native_hp.py` and eight offline provenance/safety tests (all passed; four original scout tests also passed). The helper rereads SHA-verified scout contexts using exact game PID/start/build; it can call an already-running native reader or invoke a previously deployed, SHA-verified executable once when the reader session has expired. No Lua dependency, addon binding, gameplay input, game-memory write or VM restart. Of the earlier 39/26 structural neighborhoods, 37 Lab-1 and 24 Lab-2 distinct 100-byte regions met the stricter saved-context selector (nonoverlapping, 3,700/2,400 requested bytes). Full live rereads retained the level/65536/three-HP layout in **2/37 Lab-1** and **14/24 Lab-2** regions; **35/37** and **10/24** respectively lost it as surrounding bytes were overwritten. The survivors still read **18208** and **10635** in their three HP slots, but this is static equality, not player ownership, max-HP determination or proof across a game restart. Guest snapshot SHA256: Lab-1 `E7E5CC0865324B76F73BE2F868AD1FF55DEDAA2166828E8E743BE8DD9A551D8D`; Lab-2 `38E4A498F071E4B638ACDA9AD895D501F8FB89386601D8A02F055ED90F1302F9`. Ignored provenance: `artifacts/native-current-health/lab1/reread-67a34082ea3f4373a03998d0728863fd/` and `lab2/reread-cbb2d38855a243d4a640cc78733f776d/`. Next gate: find an independent player-owner/root relationship and changed-state correlation before native live integration; abilities/resources remain pending.

**October 31 ~14:42 EDT — NATIVE-FIRST PLAYER TELEMETRY PRIORITY + TWO-LAB READ-ONLY HP DISCOVERY:** Joey explicitly prefers direct native/game data to expanding the scaffolding Lua addon. This decision is now durable in AGENTS.md, and the six-stage [native-first telemetry roadmap](planning/native-first-telemetry-2026-10-31.md) records gates for HP, class resources, abilities/cooldowns/casts, .NET integration, and complete-restart recovery. New reusable scripts/scout_current_native_health.py invokes the existing unmodified RIFT-Lab Windows native scout via the identity-pinned cached guest session; it refuses wrong PID/start/game SHA, reader absence, stale known-build assumptions and malformed address input, and preserves SHA-verified read-only ZIP evidence. Four focused Python tests passed; actual embedded PowerShell passed AST parsing.

**Live result, not yet a usable HP locator:** Both labs' current game executable SHA **1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8** was verified in guest. Lab1 PID **8164**, start **639290507142219120**, seed HP **18208**, level **45**: high-private-memory native scout inspected **856,740,212 bytes**, stopped at **128** candidates (match cap), **39** unique neighborhoods had a triplet of HP int32 and matching level. Lab2 PID **7012**, start **639290507554340644**, seed HP **10635**, level **43**: inspected **1,073,741,824 bytes**, stopped at byte cap with **115** candidates, **26** corresponding HP-triplet/level neighborhoods. Both partial scans are real read-only native evidence, but **multiple candidate copies, no changed-state ownership proof and no current-build pointer locator** forbid promotion to trusted native HP. Earlier low-memory Lab1 pass hit 128 likely serialization/cache copies after only 3.95 MiB; the higher range deliberately avoids that confound. Ignored evidence under artifacts/native-current-health/lab1/05b1f99fd080434cbfabf660ee51a60a/, lab1/2adc2ce7c4db425194fedb9bb08eb700/, and lab2/98c31c70442a455ab676c6f6ad1a0bcf/. No input, casts, addon reload/sync, controller mutation, game restart or process-memory writes. This **does not** resolve the old-build native Power restriction, the Lab1 8-minute freshness failure, or provide direct abilities yet.

**October 31 ~14:19 EDT — BOTH LABS LIVE PLAYER DATA + CONTROLLERS VERIFIED (NO MOVEMENT):** The existing identity-checked `scripts/vm_console_native.py` screenshot and `scripts/addon_command_console.py` reviewed one-step workflow safely bound fresh read-only readers on both current RIFT clients. Lab-1 game PID **8164**, reader PID **2512**, nonce `43032b94b5364c84abce0bc1e8b27210`; Lab-2 game PID **7012**, reader PID **4300**, nonce `04bd19ebea5b43588bc6aa1e8adf3fa1`. Both in-game chat responses confirmed `Bound labN; manual feedback only` and command execution receipts confirmed input release. Lab-2's first reader (PID 2548) had terminated after a Windows partial-copy memory read (299); a new exact-binary, same-target reader was launched and verified before the reviewed bind. All six addon files had passed PC/Lab1/Lab2 installed-hash and local/pinned verification earlier that afternoon.

At **18:18:55 UTC**, independently identity-/nonce-pinned receivers PID **23264** (Lab1) and **37376** (Lab2) delivered strictly fresh **candidate-region** observations captured just **22 ms apart**; two advancing outer/addon sequence pairs were also verified separately for each lab. Lab-1 player `u035400012FA2D207` had HP **18208/18208** and XYZ **(7405.86, 863.58, 2931.48)**; Lab-2 player `u035400012DFEB5BC` had HP **10635/10635** and XYZ **(7153.22, 825.95, 3162.86)**. Both showed stationary XYZ across their short two-sample checks; combat remained unavailable. Full-scan freshness on Lab1 remained `warming`, but the independently bounded 512 MiB candidate-region source passed strict scoped freshness. Snapshot receipt SHA256: Lab1 `6a4cd199f45a6a865b5ec18f4013b7e6615a260980011b03600590b948e868e7`, Lab2 `e9dd500b9df9f8428b81277c111667e76d87853d0be422e4a979d80afcb35d36`. Evidence: ignored `artifacts/screenshot-current-20261031/lab1-bind-final-1758/`, `lab2-bind-1814/` under the same parent, and `artifacts/reader-current-20261031/`; final read-only Workbridge job `rr2-two-lab-live-final-snapshot-20261031-a`.

Both main-PC controller tasks were subsequently authenticated **connected/ready**, guest disarmed and idle, `desktopInputsDown=[]`, no recovery required, and the unchanged per-VM SQLite queue had **no holder, pending or active requests**. This verifies a live **point-in-time telemetry snapshot**, not a perpetually refreshing dashboard or qualified movement. **The earlier Lab-1 480-second freshness failure (maximum 7.565-second gap vs 4.5-second limit) is still unresolved.** Do not relax it or initiate movement without a new full-duration pass; recover absent services on demand, but never silently rebind the addon or reset the queue.

**October 31 ~12:03 EDT — LIVE TWO-LAB CONTROLLER + GUEST-AGENT RECOVERY VERIFIED:** The main-PC controller lifetimes are now owned by existing Workbridge managed-helper on-demand tasks rr2-controller-lab1 and rr2-controller-lab2 (Limited interactive user, unlimited lifetime, IgnoreNew, **no boot/logon trigger**), executing tracked scripts/controller_task_entry.py directly. Independent subsequent bounded jobs authenticated each API; controllers remained alive, held their per-VM console reservations and retained the existing SQLite coordination queue. Both VMware guests had RIFT running but no live control agent, despite stale Oct30 managed-fleet-20261029 launcher state. Exact guest release agent-362ecd5a1be3, launcher and game binary hashes, VM/machine identity, per-lab port and empty prior input journals passed. New tracked scripts/Ensure-GuestAgentTask.ps1 started each missing agent as a **triggerless, Limited/Interactive Windows Session 1** task. Fresh authenticated controller status on **both labs** returned host.connected=true, coordination ready, exclusive console held, agent disarmed/idle, no recovery required and desktopInputsDown=[]. Independent guest inspections confirmed task Running, zero triggers, PT0S unlimited lifetime and IgnoreNew policy; agent processes were PID **936** (Lab1) and **1912** (Lab2), while RIFT game PIDs were **8164/7012** and VMware PIDs **44308/20020** at this checkpoint (all time-scoped identities). scripts/ensure_guest_agent.py --lab all independently reused both healthy instances with no duplicate start. scripts/control_client.py now ensures the guest dependency for live capture, reviewed arm and action, while inert status and cleanup operations do not start an absent guest. Tests: 11 operational-dependency, 9 guest-agent/wiring and 8 control-client tests passed (28 total), plus Python compile and Windows PowerShell parse. **No game input, VM/game restart, lease reset or addon rebind occurred.** This verifies live control connectivity, **not** fresh addon/reader/player telemetry or Lab1's previously failed sustained freshness gate. See [operational dependency workflow](workflows/operation-dependencies.md) and [guest launcher reference](reference/guest-agent-launcher.md).

**October 31 ~11:28 EDT — HISTORICAL CONTROLLER CODE CHECKPOINT (superseded by the ~12:03 live recovery above):** Joey corrected the architecture: operations own their prerequisites; do not suggest a routine manual controller launch. Durable rule now in AGENTS.md and [operational dependencies guide](workflows/operation-dependencies.md). New shared `scripts/operation_dependencies.py`, tracked `scripts/controller_host_entry.py`, `scripts/ensure_controller.py`, and integration in `scripts/control_client.py` (per-lab fleet configs, `--no-auto-start` opt-out) probe existing endpoints, serialize same-lab starts, verify fresh VM identity and runtime/config hashes, preserve the existing SQLite coordination queue and disarmed startup, re-probe after launch, and refuse duplicates/stale identities. Ten focused unit tests passed. **Live controller recovery remains BLOCKED under Workbridge:** its bounded command-job containment is incompatible with the current controller's required uncontained lifetime. Direct detached launch rejected by the existing guard; a single on-demand Windows Task Scheduler trial also did not pass that guard, and the owned failed task was removed. Code now fails immediately with `persistent-launcher-unavailable-in-bounded-job`, never bypasses containment. Both RIFT clients were independently present earlier, but controller endpoints remain unavailable; no fresh player telemetry or movement verified. Next: provide a supported uncontained process-management launcher, then test actual two-lab startup and reader/receiver freshness without input. This is a safe partial milestone, not a completed player-dashboard recovery.

**October 31 ~10:17 EDT — three-installation Lua addon sync IMPLEMENTED and VERIFIED:** New `scripts/addon_sync.py` and `scripts/addon_sync_guest.ps1` implement `check|sync|verify` on the main Windows PC and either/both VMware labs; see [workflow](workflows/addon-sync.md). A current read-only check found all six Lab-1 files matching and pinned, all six main-PC files matching but unpinned, and Lab-2 `guidance.lua` **Offline** (identical to Lab-1's Oct30 failure). Main-PC copies were pinned; Lab-2's Offline placeholder was preserved under a unique same-directory backup after a failed-safe cross-directory backup attempt, and the exact source `guidance.lua` SHA256 184A9E86D9F493A147B521EF5D04AC02AFF8B8A2DBF948A91D11DD74132102CE installed/pinned. **Independent `verify --target all` succeeded, exit 0**: PC/Lab1/Lab2 all six hashes match the repo and are present, locally readable, not Offline and Pinned. Evidence: ignored `artifacts/addon-sync/20261031T141653Z-5eda9e63/`. User-submitted subsequent screenshot shows `Guidance Initialised` without a visible addon error, but not a newly measured reader binding/freshness gate. No gameplay input, VM lifecycle, or game reload was performed by sync. **The separate Lab-1 sustained telemetry freshness failure remains unresolved; do not resume movement until requalification.**

**October 30 ~17:26 EDT — optimized Lab 1 live scanner FAILS sustained movement-feedback gate:** Candidate-region optimized reader SHA256 A4F6D9329A25695006F23695D776A8904A48FFAD487BA82BBABC4868270DB860 was successfully launched as guest PID 14232, bound to current addon nonce c0aa788dc0b74abbac7150bd511842dd with reviewed released input; strict two-sample feedback and action-readiness gate passed. Host controller was safely restored as PID 11616 and ready/disarmed/idle with no held inputs. **The full 480-second no-input strict observation did NOT qualify**: 474 advancing accepted fast-scoped receipts, 298 temporary not-fresh polls, worst no-new-valid-receipt gap **7.5649 sec** vs <4.5sec required, despite fast-scan median/P95 **132/149 ms**. Stable game/player/epoch, no movement input. Evidence independently checked, SHA256 FAC29EF3E85931505253CA42DF51C38A220E11BDC46E73AC82A637079F1D367E. See [optimized Lab 1 live failure and recovery plan](validation/lab1-fast-region-sustained-failure-2026-10-30.md). Do not attempt movement until cause fixed and fresh 8-minute qualification passes.

**October 30, 16:57 EDT — new fast-region reader BUILT AND OFFLINE VALIDATED, NOT DEPLOYED:** New standalone Windows x64 bundle at ignored artifacts/two-lab-resume-20261030/fastcandidate-published-01/RiftReader2.Live.exe, SHA256 A4F6D9329A25695006F23695D776A8904A48FFAD487BA82BBABC4868270DB860 (old deployed bundle SHA 322241A4...). Exact SDK 10.0.302, locked restore, Release build (zero errors/warnings), 561 .NET tests, six focused fast-region tests, format, real Lua/C# contracts, 1155 Python tests (2 skipped), and PS5-compatible native smoke all passed. The normal PowerShell 7 validation wrapper could not run because pwsh is not installed/available, so equivalent sections were tested directly and the limitation documented. No VM binary changed or movement input issued. Lab 1 strict telemetry still FAIL after 16.214-sec warmup gap; new build has not yet proved any live improvement. See [fast candidate reader build checkpoint](validation/fast-candidate-reader-build-2026-10-30.md).

**October 30, 16:49 EDT — Lab 2 strict eight-minute telemetry PASS independently verified:** The full read-only 480-second observation produced 376 distinct advancing receipts, 946 valid polls, maximum no-new-receipt gap **4.036 seconds** (under the 4.5-second bound), scan p50/p95/max 776.814/867.699/1505.419 ms, stable player/epoch and zero observer input. Five transient not-fresh polls occurred; clock synchronization remains an assumption. The source artifact checksum and structural metrics passed independent verification. See [Lab 2 eight-minute feedback acceptance](validation/lab2-eight-minute-feedback-acceptance-2026-10-30.md). This does NOT qualify Lab 1's failed 16.214-second gap or live movement. At ~20:49Z both hosts were authenticated, connected, disarmed and idle with no held keys, but earlier reader epochs had expired and must not be reused.

**October 30, 16:23 EDT — both lab controllers/readers operational, no movement yet:** Exact Lab1/2 RIFT game PIDs9928/7220, private receivers24588/28860, new one-hour readers8120/7828, reviewed nonce binding, strict source pins and independently advancing samples verified. New detached identity/hash-pinned host controllers PID51076/57852, Session2/inJob=false, both guest-connected, console exclusive, separate SQLite resource, disarmed/idle with zero held keys. Lab2 eight-minute fixed no-input observation STARTED and not yet accepted. Lab1 second full 480s diagnostic again FAILED: 245/252 accepted, five warming observations and one incomplete scan; max strict receipt gap 16.214sec. Root-cause engineering opportunity: both active readers published Oct29 21:56 UTC BEFORE candidate-region fast scan source commits Oct30 03:15–03:43 UTC. New optimized binary still requires build, tests and live qualification; do not weaken freshness gates or perform movement. See [current two-lab controller/reader recovery](validation/two-lab-current-controller-and-reader-recovery-2026-10-30.md).

**October 30, 16:08 EDT — Lab1 full-source gap diagnosis:** Two independent no-input probes show receiver sequences 895–899 were delivered inside an apparent **18.18-second strict-acceptance outage** (outer 894→900). Guest reader stdout confirms six consecutive scan-complete, selection-selected, delivered-http-200 reports with **freshness=warming** between 20:02:03 and 20:02:16 UTC, followed by freshness=fresh at 20:02:18. Strict poll calls were fast (median 3.74ms, max23ms). This is upstream source freshness/warmup suppression, NOT a stalled receiver or proven memory-scan hang. A later 120s no-input window accepted 63 distinct new receipts with max 3.174s gap, showing intermittency rather than a permanent failure. The exact trigger of warmup remains unproved; instrument candidate sequence/reason without weakening source freshness gates or claiming a full 8min pass. See [freshness warmup investigation](validation/lab1-freshness-warmup-investigation-2026-10-30.md).

**October 30, 15:57 EDT — Lab1 controller recovered; 8-minute feedback NOT qualified:** 480s strict observation: 297 distinct receipts, 928 valid polls, 23 freshness misses; scan median/p95/max 1.03/1.53/2.09 sec; stable player/epoch and zero planar drift. Two observed missing-new-receipt gaps **5.043s and 4.542s** exceed 4.5s movement freshness target, each with receiver sequence delta +3; monitor miss vs delivery stall not proven. Do NOT lower movement gate. New identity/hash-pinned detached host PID51076 Session2/inJob=false is verified connected to RIFT PID9928, holding console mutex, coordination ready, disarmed/idle/zero inputs, no recovery needed. Strict Lab1 source continued advancing after host startup. Lab2 remains controller-offline and addon unbound. See [Lab1 feedback and controller checkpoint](validation/lab1-feedback-window-and-controller-2026-10-30.md).

**October 30, 15:45 EDT — two-lab telemetry milestone 1:** Both RIFT clients and guest game identities reconfirmed; both preexisting receivers are verified alive and directly reachable on their host-only IPs. Two new one-hour readers launched (Lab-1 PID 8120, Lab-2 PID 7828). Lab-1 reviewed bind succeeded and released input, selected nine candidate frames, and passed strict source pin/advancing-addon feedback; read-only 3-second smoke window passed. Eight-minute sustained observation STARTED, not yet accepted. Lab-2 reviewed rebind was refused by the addon because no prior binding was active; a later fresh screenshot showed hostile Sinister Devil/combat cues, so the separately prepared chat action was NOT executed. Host controllers remain intentionally offline for console maintenance; no movement trial or queue reset. See [Milestone 1 validation](validation/two-lab-telemetry-recovery-2026-10-30.md).

**October 30, 15:17 EDT — separate ChatGPT Chat telemetry audit dispatched:** The coordinator submitted a new message through the Windows ChatGPT desktop application's Riftreader2-project new-chat composer (UI submission confirmed; the assignment text appeared in the conversation). The assignment is saved under ignored artifacts/two-lab-resume-20261030/phase2-workers-20261030/desktop-chat-telemetry-assignment-20261030.txt (SHA-256 b15744f37ddf0224459cb86fc9ec1dc6390cd3efed6dade52ca31b25a37800ba). The delegated Chat-mode worker must use the **maximum available agents and subagents** (target lead plus six if supported), avoid cloud Codex CLI because usage is exhausted, audit Lab1/Lab2 telemetry and defensive-feedback in read-only mode, and not change VM/game state or shared Git sources. Expected output: ignored artifacts/two-lab-resume-20261030/phase2-workers-20261030/desktop-telemetry-audit-20261030.md. The coordinator retains gameplay input authority and integration/commit ownership. **Dispatch does not prove the review completed, how many subagents were available, or the actual selected model.** GPT-6 and Extra High were requested, and the worker was instructed to verify them.

**October 30, 14:25 EDT — LAB-1 ADDON LOAD ERROR REPAIRED AND VERIFIED LIVE:** After the snapshot rollback, Lab-1 guidance.lua in the OneDrive AddOns directory was an Offline/reparse placeholder, while the five other files and manifest matched the source checkout. Lab-2 had all six locally readable and matching checkout hashes. The Lab-1 repair preserved the defective placeholder under guidance.lua.offline-backup-6a5637e766fb, replaced only guidance.lua with verified bytes from addon/RiftReader2/guidance.lua (SHA-256 184A9E86D9F493A147B521EF5D04AC02AFF8B8A2DBF948A91D11DD74132102CE), and verified all six installed hashes, local OneDrive pins, and absence of Offline flags. Game PID 9928 / exact game start identity remained unchanged. The reviewed /reloadui completed with verified input release; a fresh screenshot displayed the ordinary Readiness/Casting UI without the prior error. A separate reviewed /rr2guide status produced **RR2 GUIDANCE UNBOUND** and its binding instruction in live game chat, proving guidance's slash handler loaded. This verifies addon load/status only, NOT a fresh current reader binding, position feedback, or movement. Lab 2's files were untouched. Canonical six-file source: Git-tracked addon/RiftReader2/. Evidence: ignored artifacts/two-lab-resume-20261030/lab1-guidance-repair-01/, lab1-guidance-reload-01/, lab1-guidance-status-01/, lab1-readable-addon-hashes.json, and lab2-readable-addon-hashes.json. No addon source change needed. For further movement: bind a current reader nonce, requalify position telemetry, then check live controller ownership and action gates.

**October 30 two-lab post-reboot diagnostic handoff (13:53 UTC):** Both guests passed their doctors with cached logins and Codex CLI 0.165.0. Guest process inventories succeeded (Lab-1 161; Lab-2 191) and showed **no RIFT process in either guest**. Lab-1's private controller host config was updated to its new VMX in RIFT-Lab-1 (Lab-2 unchanged); the static two-lab fleet now returns configuration-valid. BOTH authenticated host operator APIs still refuse connections (Lab-1 49811; Lab-2 49921); host controllers, game/agents and live feedback are **not ready**. The every-login cached credential fallback was previously fixed/committed at e1b9f1e; 40 focused tests passed. See [current two-lab movement handoff](workflows/two-lab-movement-resume-handoff-2026-10-30.md) and [superseding resume prompt](workflows/two-lab-movement-resume-prompt-2026-10-30.md). Historical Oct 29 Lab-2 arrivals are not current-run evidence.

**Post-reboot Lab-1 guest access restored (October 30):** VMX now resolves to
`C:\\rift modding\\VMs\\RIFT-Lab-1\\RIFT-Lab.vmx`. The guest session checks
its current cached-credential target on every login and falls back to the
explicit old-path Lab-1 cache only when absent (no credential export or rewrite).
`lab_codex.py doctor --lab lab1` passed with `status=ready`, guest login
available, Codex CLI `0.165.0`, VM PID `11164`, VNC `5905`. Independent
`lab_guest_probe.py --lab lab1` succeeded (161 guest processes) and confirmed
RIFT was **not** running. Controller API/agent readiness has not been retested;
this recovery verifies guest access, not the game controller.

**Pre-reboot Lab-1 controller recovery:** The October 30 VMware rollback to
`baseline-codex-connected-lab1-20261029` succeeded and the guest/Codex doctor
is ready. Lab-1 RIFT was absent and main-PC controller API `127.0.0.1:49811`
still refused connections. VNC 5905 was identified under the restored VMX
identity; older below references to a missing listener precede this rollback.
All VM/game/controller PIDs become stale after Joey's planned host reboot.
Read the [reboot handoff](workflows/lab1-controller-handoff-2026-10-30.md)
and [full incident report](validation/lab1-controller-recovery-incident-2026-10-30.md)
before recovery. No host controller was relaunched by the rollback.

**Resume package:** [Movement handoff](workflows/movement-handoff-2026-10-29.md)
and [researched resume prompt](workflows/movement-resume-prompt-2026-10-29.md).
Next priority: restore the Lab-1 main-PC controller and guest RIFT/agent
readiness, then repeat a bounded chosen-coordinate trial on safe terrain using
fresh bindings and calibrations.

**Fast feedback and chosen-coordinate follow-up — LAB-2 ACCEPTED; LAB-1
CONSOLE RECOVERY NEEDED:** The former ignored 6 GiB Lab-1 wrapper is replaced
by tracked [per-lab scan limits](../config/live-reader-scan-limits.json): 4 GiB
by default and 6 GiB for Lab-1. Anchored 512 MiB candidate-region observations
were measured at 155.45–175.69 ms (roughly 155–178 ms) in retained Lab-1
low (`artifacts/practical-movement-20261029/lab1-onegib-postturn-forward-run-01/feedback/next-1476-1477-receipt.json`, local evidence)
and high (`artifacts/practical-movement-20261029/lab1-onegib-postturn-forward-run-01/feedback/barrier-1473-1475-receipt.json`, local evidence)
receipts,
while the complete multi-gigabyte scan remains the fallback rather than being
removed. Lab-2 accepted a reviewed `rebind` to reader nonce
`9f9bbf86987d4b108a3218bcd47056dc` without `/reloadui`; the unchanged game
process identity is in the console execution receipt (`artifacts/practical-movement-20261029/lab2-headroom-rebind/execution.json`, local evidence),
and the successor reader then produced a bound
calibration result (`artifacts/practical-movement-20261029/lab2-headroom-wcal-run-02/result.json`, local evidence).

The current feedback-headroom and anchor-before-action ordering changes produced
two accepted Lab-2 paths. A straight reviewed run arrived after two W pulses
(208 ms total), ending 0.095 planar units from its chosen point
(result (`artifacts/practical-movement-20261029/lab2-reorder-forward2-run-01/result.json`, local evidence)).
A separate reviewed chain completed a 50 ms D turn without claiming heading,
then a fresh 150 ms W calibration, then two W pulses (263 ms total), ending
0.100 planar units from its chosen point
(turn (`artifacts/practical-movement-20261029/lab2-reorder-turnforward-turn-run-01/result.json`, local evidence),
calibration (`artifacts/practical-movement-20261029/lab2-reorder-turnforward-cal-run-01/result.json`, local evidence),
arrival (`artifacts/practical-movement-20261029/lab2-reorder-turnforward-goal-run-01/result.json`, local evidence)).
An independent repeat completed only its reviewed 50 ms D turn; the next
pre-input capture (`artifacts/practical-movement-20261029/lab2-reorder-repeat-cal-probe-01/capture/image.bmp`, local evidence)
showed nearby bears, so the calibration and forward stages were deliberately
not reviewed, armed or run. That safety stop remains valid. A later independent
repeat on cleared terrain completed a fresh reviewed 50 ms A turn, a post-turn
150 ms W calibration, and a calibration-derived 1.5-displacement forward goal.
It reported `ARRIVED` after two W actions (219 ms total), ending 0.061 planar
units from that point
(result (`artifacts/practical-movement-20261029/lab2-reorder-repeat2-goal-run-01/result.json`, local evidence)).
This establishes one independent repeat of the narrow reviewed
turn-calibrate-forward flow, not arbitrary-coordinate steering, changing-world
reliability or 3-D navigation.

A stronger Lab-2 trial fixed X/Z goal `(7139.149, 3191.491)` before a reviewed
20 ms D turn and kept that exact point through the fresh post-turn W calibration
and all three movement preparations
(pre-turn review (`artifacts/practical-movement-20261029/lab2-fixedgoal-turn-plan-01/review.json`, local evidence)).
The first two movement executions expired at the lease/pre-arm boundary without
an action artifact or input; both ended disarmed with no sampled input down
(run 1 final (`artifacts/practical-movement-20261029/lab2-fixedgoal-run-01/final-status.json`, local evidence),
run 2 final (`artifacts/practical-movement-20261029/lab2-fixedgoal-run-02/final-status.json`, local evidence)).
The third preparation preserved the same goal and reported `ARRIVED` after one
44 ms W pulse, ending 0.057 planar units away. Release succeeded, and final
status was disarmed, idle, recovery-free and showed no sampled input down
(accepted result (`artifacts/practical-movement-20261029/lab2-fixedgoal-run-03/result.json`, local evidence),
action (`artifacts/practical-movement-20261029/lab2-fixedgoal-run-03/action-1.json`, local evidence),
final status (`artifacts/practical-movement-20261029/lab2-fixedgoal-run-03/final-status.json`, local evidence)).
This proves one fixed-before-turn reviewed coordinate arrival in the retained
Lab-2 epoch; it does not establish arbitrary-coordinate routing or 3-D arrival.
An independent second fixed-goal workflow then selected X/Z
`(7138.650, 3192.951)` before another reviewed 20 ms D turn, preserved that
exact point through a fresh 150 ms W calibration, and reported `ARRIVED` after
one 52 ms W action. It ended 0.010 planar units from the goal; release succeeded,
and final status was disarmed, idle, recovery-free and showed no sampled input
down
(pre-turn review (`artifacts/practical-movement-20261029/lab2-fixedgoal-repeat-turn-plan-01/review.json`, local evidence),
calibration (`artifacts/practical-movement-20261029/lab2-fixedgoal-repeat-cal-run-02/result.json`, local evidence),
arrival (`artifacts/practical-movement-20261029/lab2-fixedgoal-repeat-goal-run-02/result.json`, local evidence)).
This is a second independent reviewed success in the same retained Lab-2
game/reader epoch. It improves repeatability evidence for this narrow planar
procedure, but still does not prove arbitrary goal selection, 3-D navigation,
changing-world reliability or operation on Lab-1.

The stalled-VNC cleanup fix at `3253ece` then completed and saved a new Lab-2
live capture through the patched client
(capture receipt (`artifacts/practical-movement-20261029/lab2-patched-console-capture-01/capture/capture.json`, local evidence)).
That is a Lab-2 console-path check only. Lab-1 still has no listener after its
reset and remains a separate recovery task; the Lab-2 result does not qualify
Lab-1's console.

Lab-1's reviewed 96 ms W pulse was delivered and released, and a later retained
fast observation placed the character at `(7417.4199, 2926.6099)`, 0.081 planar
units from fixed chosen point `(7417.5, 2926.62)`
(post-timeout observation (`artifacts/practical-movement-20261029/lab1-repeat-chosen-final-posttimeout-observe-01/next-2306-2307-receipt.json`, local evidence)).
The synchronous runner timed out before accepting that observation, so this is
physical arrival evidence, not an accepted movement result. After the later
Lab-1 reset, the latest host check found no VNC listener and three guest audits
found no RIFT process (latest audit (`artifacts/practical-movement-20261029/lab1-cold-game-audit-01/result-03.json`, local evidence));
Lab-1 therefore is not currently console/game ready. All arrival numbers above
are planar X/Z evidence for the exact retained game/reader epochs, not 3-D,
unattended navigation or patch-stable qualification. Next practical task:
restore Lab-1's console listener and game, then obtain a clean independently
reviewed repeat on safe terrain before expanding the steering workflow.

**Practical two-lab waypoint follow-up — BOTH PLANAR TRIALS ARRIVED:** With the
optimized reader, Lab-1 used its fresh W/Q calibration to reduce planar goal
distance from 0.648 to 0.071 units in two feedback-driven actions; Lab-2 used
its explicit S-only calibration to reduce planar distance from 1.003 to 0.011
units in two actions. Both results include verified release, STOP/disarm and a
distinct advancing stationary confirmation. These are planar X/Z arrivals,
not 3-D arrival evidence: Lab-2 was on a slope and its Y changed by about 0.64
units while the 1-D controller intentionally evaluated planar distance. See
the retained Lab-1 result (`artifacts/practical-movement-20261029/lab1-goal-run/result.json`, local evidence)
and Lab-2 result (`artifacts/practical-movement-20261029/lab2-goal-run/result.json`, local evidence).
The new addon files were installed on both guests without reloading the UI.
Lab-1 then accepted a reviewed live `rebind` to a successor reader without a
reload (execution (`artifacts/practical-movement-20261029/lab1-rebind-01/execution.json`, local evidence));
Lab-2's already-loaded addon did not expose the newly installed command until
`/reloadui`, as expected for changed Lua source. Lab-1's scan used a temporary,
ignored 6 GiB launcher wrapper after its readable-private-memory total crossed
the prior 4 GiB budget; this is an experiment-specific workaround, not durable
tracked configuration. The full repository gate passed; retained local evidence
is `artifacts/validation/20261030T001410Z-5b54bcb9`.

**Automated two-lab movement trial — PARTIAL LIVE RESULT:** Lab-1 completed one
bounded 2-D waypoint arrival using two feedback-driven pulses (147 ms total),
ending 0.119 units from its goal. STOP/disarm preceded an independently advancing
stationary confirmation. Its repeat stopped after one pulse when fresh feedback
became unavailable. Lab-2 qualified an explicit S-only 1-D calibration, but both
goal attempts stopped before arming; no Lab-2 arrival is accepted. All attempted
sessions released inputs and their queue leases. Reliable movement on both labs
remains unproved: Lab-2's acquisition outages included a 56.7-second interval.
Checkpoints through `1a07583` correct scan-interval timing, pre-arm readiness,
post-action acquisition barriers and released arrival confirmation. The final
movement code gate passed 549 .NET tests. A subsequent buffer-reuse optimization,
`2d38866`, passed 551 .NET tests and ran 1,068 Python tests (1,066 passed, two
skipped), plus native/Lua checks. It removes per-chunk accumulator allocations;
it has not been deployed to the labs, and its live effect remains unmeasured. See the
[movement trial report](validation/automated-movement-two-lab-2026-10-29.md)
for evidence, remaining acquisition work and final cleanup. Live input has ended;
the bounded journal finished, both temporary guest readers were stopped, and
both temporary receiver processes/listeners are absent. Terminal receipt hashes
and cleanup were independently verified at 22:02:53Z.
Both game processes remain running and their control hosts are connected/ready,
disarmed and idle, with no sampled desktop inputs down.

**Two-lab live guidance hour — ROUND TRIPS AND BOUNDED MOVEMENT VERIFIED:**
Both labs accepted separate reader bindings and displayed independently calculated
guidance using their own fresh game/reader/player identities. Lab-2 displayed a
changed calculation to the same destination after a reviewed 150 ms backward
pulse (5.00 to 5.62); Lab-1 reproduced this after a reviewed 150 ms forward pulse
(5.00 to 5.99). Exact calculations and cleanup are recorded in the
[hour report](validation/two-lab-guidance-hour-2026-10-29.md). Both pulses have
delivery, release, API displacement and normal queue/host cleanup evidence.
Movement-triggered invalidation remains unproved: result expiry preceded input.
The helper now uses a strictly newer post-input receiver observation instead of
a slow GuestOps recheck; one verified execution fell from 14.627 s to 2.347 s.
A transient stale-receipt follow-up retains the four-second deadline and never
retries input. Full gate: `20261029T194027Z-ab9a7a36` (540 .NET, 1,008 Python
run/1,006 passed/2 skipped, 110 Lua, 22 shared cases, two synthetic round trips).
Native lab Codex chats supplied guest-local checks and cross-lab arithmetic
reviews via the main coordinator. The live receiver was reused serially;
simultaneous live collection is not established by this experiment.
Both bounded readers subsequently terminated and the temporary receiver was
stopped. Final control hosts remain connected/ready, disarmed and idle, with no
held desktop inputs or queue holders; see the report's final cleanup evidence.

**Native Codex pipeline collaboration - OFFLINE BOUNDARIES VERIFIED:** Lab-1
traced installed observation production, Lab-2 traced guidance acceptance and
invalidation, and the coordinator relayed a cross-review. The resulting
focused Lua tests exercise exactly 10 seconds versus over, and exactly 0.5
coordinate units versus over, with an independently fresh observation. These
are offline source tests, not live movement or full-game restart proof. See
[pipeline review](validation/native-codex-pipeline-boundaries-2026-10-29.md).

**Native Codex complementary review - PASSED WITH LAB-1 FOLLOW-UP:** Both
guest chats completed concurrent read-only tasks and a coordinator-relayed
review. Lab-1 reported its guidance.lua offline/recall attributes despite a
running OneDrive process; Lab-2 checked installed guidance freshness logic and
the manifest/main startup dependency. These are disk/source observations, not
a live game test. One passive wait briefly returned `Task host changed during
passive read`; an exact-host read recovered the completed Lab-2 response. See
[review](validation/native-codex-complementary-review-2026-10-29.md).

**Native Codex addon inventory - LAB-1 FOLLOW-UP NEEDED:** At 17:37 UTC both
guest chats independently reported their Windows identities and no RIFT process.
Lab-2's installed TOC, guidance.lua and main.lua matched the main checkout at
`d9760e7`. Lab-1's TOC and main.lua matched, but its guidance.lua had a recall
attribute and was intentionally not opened or hashed. This is not a verified
read failure or proof of loaded addon state. See the
[native inventory](validation/native-codex-addon-inventory-2026-10-29.md).

**Browser Workbridge guest probe - BOTH LABS PASSED:** Normal ChatGPT in the
in-app browser launched two overlapping Workbridge jobs that independently
listed guest processes through VMware GuestOps, without invoking guest Codex.
Both returned exit 0 and the browser displayed the final report. Chrome showed
completed response-load errors even for a simple control; its underlying issue
is unresolved, while the in-app browser is a verified workaround. See
[the test](validation/browser-workbridge-codex-free-2026-10-29.md).

**Browser ChatGPT + Workbridge two-lab diagnostic - PARTIAL PASS:** A normal
browser ChatGPT chat submitted both existing `lab_codex.py doctor` commands via
Workbridge; separate overlapping jobs finished exit 0 with ready diagnostics
for the correct distinct labs. The browser's final answer and a follow-up failed
to render, so the coordinator verified actual job outputs independently. The
route uses VMware GuestOps and the installed Codex CLI for preflight; it does
not prove an independent guest AI task. See the
[comparison](validation/browser-workbridge-two-lab-2026-10-29.md).

**Native Codex two-lab teamwork - SIMPLE TASK PASSED:** The main-PC chat sent
read-only prompts to existing native remote chats in both labs. Each executed a
local command, reported its distinct machine name and calculated the same
guidance example. The main PC relayed Lab-1's result to Lab-2 for comparison;
Lab-2 agreed and supplied a stale-position counterexample. Initial tasks
overlapped; a narrow Lab-2 process check was corrected in a follow-up. This
proves a small native chat/task/handoff cycle, not automatic file sharing or
live RIFT readiness. See [verification](validation/native-codex-teamwork-2026-10-29.md).

**VM snapshot baselines - CREATED:** Both powered-on labs now have verified
named VMware snapshots, including memory; Lab-2's older snapshot remains.
The script uses cached encrypted-VM credentials through a private console and
independently lists the result. Both native Codex host reads passed afterward;
restoration has not been tested. See [lab snapshots](workflows/lab-snapshots.md).

**Sequential reboot check - BOTH CODEX HOSTS PASSED:** Lab-1 and Lab-2
automatically reconnected under their existing identities after fresh Windows
boots. Lab-2's first reboot exposed a competing packaged desktop server and
six HTTP 409 log rows; disabling its per-user `OpenAI.Codex` startup task,
as already done on Lab-1, resolved the observed conflict on a second reboot.
Both settled checks reported zero 409s and main-app exact-host reads succeeded.
User logon is required; game readiness was not verified. See the
[two-lab reboot check](validation/two-lab-codex-reboot-2026-10-29.md).

**Both native Codex hosts - LOGON START VERIFIED:** Lab-1 now uses
`RiftReader2-CodexRemote-Lab1`, an interactive limited logon task with an
Explorer handoff, matching Lab-2's architecture. A fresh Lab-1 reboot at
16:21:09Z produced automatic dispatcher and non-admin worker receipts; the
worker reported connected under the original Lab-1 environment ID. Main-app
exact-host reads succeeded for both labs. Lab-1 uses shorter delays and records
an already-online conflict without stopping an existing server. After an
earlier duplicate produced 409 warnings, Lab-1's package-specific Windows
startup task was disabled; the app remains available to open manually. The
final reboot and 105-second settled check showed no app duplicate or 409.
Both starts
require user logon; neither establishes game-control readiness. See the
[Lab-1 startup verification](validation/lab1-codex-autostart-2026-10-29.md).

**Lab-2 native Codex auto-start - VERIFIED AFTER REBOOT:** One per-user
interactive/limited scheduled task dispatches the existing native host via
Explorer after logon. On the 16:01:04Z reboot, the task fired automatically;
fresh dispatcher and worker receipts reported Session 1, non-admin,
`connected`, `RIFT-LAB-2`, and the existing native environment ID. Main-app
exact-host read passed. It requires `mrkoo` to log on; this is not a pre-login
service. RIFT and the guest control agent were not running. See the
[startup verification](validation/lab2-codex-autostart-2026-10-29.md).

**VM Windows names and repeated reboot - VERIFIED:** Both guests now report
`RIFT-LAB-1` and `RIFT-LAB-2`; final boots were 15:44:08Z and 15:45:07Z.
The main app successfully read each existing native Codex host after reboot.
Lab-2 required a normal signed-in Explorer-session host start; it then reported
connected under its existing environment ID and the earlier HTTP 409 did not
recur. Lab-2 automatic host startup is unverified. Name-bound control configs
were repaired, and successor main control hosts are running with reconciliation
required. RIFT and guest control agents were absent after the final reboot;
game-input readiness remains unverified. See the
[rename and reboot checkpoint](validation/vm-names-reboot-2026-10-29.md).

**Native Codex device connections - BOTH PAIRED; REMOTE READS VERIFIED:**
Both native guest daemons were already running and connected. Joey clarified
that the main PC was at code entry and the Allow error was inside a VM.
Exactly one native CLI pairing response per lab was privately passed to the
main app; successful remote-data reconciliation followed at 11:02 EDT for
Lab-1 and 11:12 EDT for Lab-2. Main-app host discovery and explicit
`read_thread` calls then returned existing remote data from both exact hosts
without tool errors at 11:14 EDT. Both have distinct environment IDs and
auto-connect enabled despite cloned Windows display names. Temporary private
codes were deleted. Initial host-not-found errors were registration races,
not persistent failures. No SSH, new chat, guest shell-execution test, RIFT
input or VM/game restart was used. The VM desktop Allow error itself remains
unclassified; the native CLI route supplied the working pairing mechanism.
New-job execution and reboot recovery remain unverified. See the
[pairing evidence and usage](validation/native-codex-remote-2026-10-29.md).

**Guest Codex project workflows - IMPLEMENTED AND VERIFIED IN BOTH LABS:**
Use `python scripts/lab_codex.py` for `doctor`, `dispatch`, `status`, `collect`,
`cancel`, `run` and `batch`. The ignored `.local/lab-codex.json` is configured
for the two existing guests. Main-PC source remains authoritative; jobs receive
selected frozen source files and return schema-checked, hash-bound reports.
No SSH, port, persistent service or global Codex change was needed.

The real sample batch ran both signed-in Codex CLI 0.165.0 installations in
parallel from clean source commit `47f8f2b`. Lab-1 reviewed the supplied guidance
source; Lab-2 reported matching SHA-256/lengths for all three installed sample
files. Independent review checked those reports and their task/input/VM/report
provenance. Repeated collections were identical, repeated status remained
terminal, and cancelling an already completed job was a no-op. Disposable
Windows process tests verify active cancellation and timeout cleanup of the
worker-owned CLI and its child. Both RIFT control hosts retained their exact
host/agent/VM/game identities and remained ready, disarmed and queue-idle.

Full implementation validation passed: 539 .NET tests, 999 Python tests run
(2 skipped), Lua/shared contracts, published smoke and 720 relative links.
Plan `861355c`, guest worker `9596b7f` and host workflow `47f8f2b` are committed.
See the [operator guide](workflows/lab-codex.md),
[live acceptance record](validation/lab-codex-workflows-2026-10-29.md), and
`artifacts/lab-codex-validation/live/summary.json`. The sample batch index is
`artifacts/lab-codex/batch-b241a27f-174d-479d-a905-63250cedb08e/batch.json`.
Jobs are read-only analysis/diagnostics; guest patch application, writable
repository synchronization and game-input coordination are not added by this
workflow. Continue actual project research with small explicit guest tasks.

**Two-lab native control fleet - LIVE VERIFIED:**
Both independent coordinated control hosts are connected, ready and disarmed.
Lab-1 uses agent `192.168.56.1:49810`, operator `127.0.0.1:49811`, guest
`192.168.56.128`, VNC 5905 and resource `vm:rift-lab-1`. Lab-2 uses agent
`192.168.56.1:49920`, operator `127.0.0.1:49921`, guest `192.168.56.129`,
VNC 5962 and resource `vm:rift-lab-2`. Windows refused the original Lab-2
49820 bind; the replacement pair was bind-tested and verified live.

Each host completed authenticated status, native RIFT screenshot capture,
normal queue cleanup and a managed graceful guest-agent restart. Reconnecting
one lab preserved the other lab's host, connection, VM and game identities.
Both finished ready, unarmed, not busy, recovery-free, with no sampled held
inputs, occupied queue resource or pending request. The new journals contain
zero arm/action/recover commands. This verifies connections, captures and one
reconnect per lab, not movement or automatic recovery after PC/VM restart.
Both VMware tabs are visible; Lab-2 was explicitly opened after a background
launch caused confusion about its running state.

Fleet preflight now permits cloned Windows machine names while keeping exact
per-host machine matching and distinct VM/IP/credential/endpoint guards.
The VM ownership query uses Windows' listener-filtered table classification
instead of its inconsistent passive TCP state field. Two diagnostic Lab-2
cycles did not fix that metadata; no further restart or weakened process
identity check was needed. Existing permitted `pythonw.exe` runs both hosts;
no firewall rule was changed. Both guest-local Codex CLI 0.165.0 read-only,
ephemeral diagnostic tasks completed successfully using the existing logins.

Current verified VMX/RIFT PIDs are Lab-1 `49392 / 6988` and Lab-2
`52072 / 11896`, with the same `1935...A4BE8` executable build. These supersede
the session identities in older checkpoints below. Lab-2's unreadable
OneDrive `guidance.lua` was also backed up, replaced, all six core files
hash-verified/pinned, and reloaded without the visible addon error.
Full source validation passed: 539 .NET tests, 973 Python tests run (2 skipped),
Lua/shared contracts, published smoke and 700 links. See the
[live validation and maintenance boundary](validation/control-fleet-live-2026-10-29.md)
and `artifacts/control-fleet-repair-20261029/reconnect-isolation-v3/`.

**Lab-1 Guidance load error - REPAIRED AND VERIFIED LIVE:**
The user's current screenshot showed `main.lua:6` indexing nil `Guidance`.
Installed TOC and five readable core files matched source; `guidance.lua` was
an unreadable OneDrive placeholder: Windows reported the cloud file provider
was not running. The placeholder was preserved under a unique backup name,
the exact repository guidance file installed and locally pinned, and all six
installed core hashes verified. No Lua fallback or source change was needed.
After the user reserved idle Lab-1, a guarded UI reload completed without the
error popup. `/rr2guide status` responded **RR2 GUIDANCE UNBOUND** plus its bind
instruction, proving the module and slash handler loaded. This is load/status
recovery, not a Lab-1 external guidance round trip. VM epoch stayed 68572;
current RIFT PID/start is `8388 / 639288504643259710`, same `1935...A4BE8` build.
Evidence: `artifacts/lab1-guidance-repair-20261029/`,
`artifacts/lab1-guidance-file-metadata-20261029/`, and
`artifacts/lab1-guidance-status-20261029-01/`. Input cleanup passed; RIFT remains
in world. Ordinary Casting/Readiness panels were hidden for command entry.

**Earlier fleet preflight checkpoint - SUPERSEDED BY LIVE VERIFICATION ABOVE:**
The original port-49712 control/telemetry collision was reproduced, and static
five-config fixtures passed before live migration. Lab-1/Lab-2 migration is now
verified; three/four/five active VM capacity and discovery throughput remain
unmeasured. See the
[current allocation](reference/native-vm-controls.md#multiple-vm-configuration-preflight).

**Lab-1 recovery — BACK IN GAME; GUEST OPERATIONS RESTORED:**
Joey's requested health check found a healthy game but wedged VMware GuestOps.
VMTools and VGAuth service restarts, an elevated installed-Tools Repair, and an
orderly Windows restart did not restore authenticated commands. Joey approved
restarting Lab-1; a complete orderly VM stop/start ended the old VM process and
restored GuestOps. This was the observed recovery step; the root cause is not
proved. The VM now has PID `68572`, native start ticks `134377147707331937`,
log epoch `2026-10-29T02:32:50.782Z`, VNC 5905.

Normal Glyph launch retained its saved login. RIFT returned as Atank (45) at
Thedeor's Circle, Sanctum after leaving the previous dimension during exit.
Fresh authenticated collections before/after loading show RIFT PID `8160`,
native UTC start ticks `639288387782122269`, executable
`C:\RIFT_TRANSFER\RIFT\rift_x64.exe`, SHA-256
`1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`.
Both VMware services are Running. Visible game samples were 50/46 FPS;
ReaderBridge 0.3.2 advanced 76 -> 304, Casting 0.2.3 advanced to 2843, and
Readiness loaded. The ordinary Daily Rewards popup was closed; addon panels
remain visible. All input is released. No gameplay action trial was run.

Repeated cached GuestOps collection/copy/cleanup passed. The broad addon-file
inventory exceeded its guest PowerShell time cap; a smaller launch inventory
and final exact game identity succeeded. Do not claim complete addon hashes,
field qualification, or a working external control host: the known configured
control-host endpoint still refuses connection. Evidence:
[validation checkpoint](validation/bidirectional-hybrid-2026-10-28.md),
`artifacts/bidirectional-20261028/lab1-health-check-after-restart-summary.json`.

**First live static hybrid round trip — LAB-2 PASS, INCLUDING EXPIRY:**
The addon source -> external calculation -> reviewed console delivery -> addon
display loop succeeded in Lab-2. Result 1 showed planar distance **5.00**,
**dX +3.00 / dZ +4.00 / dY +0.00** from an actual fresh API snapshot.
The addon chat accepted it with source age **1.797 seconds**, and the panel
showed about 2.1 seconds. A later no-input screenshot showed **UNAVAILABLE /
Source expired**, with active numbers removed. This is a post-limit expiry
observation, not exact threshold timing. Independent source/command/math/hash
and screenshot review passed.

Source epoch/sequence/clock/player were
`1 / 2568 / 30891.716796875 / u035400012DFEB5BC`. RIFT remained
`2700 / 639288075394270241`, build `1935...A4BE8`. The bounded reader is
`9384 / 639288371649316705`, nonce `ba60619b5e9549e8994db9e9bb571700`,
expiring automatically at `2026-10-29T03:19:24.9316705Z`. The receiver owns
`192.168.56.1:49712` (PID 24144/start `639288285817563485`). These are session
facts, not durable configuration. Evidence:
`artifacts/bidirectional-20261028/deferred-result-7fca06f4d8b04574ba4fc5c5334cfc41/`,
`lab2-result-expiry-01/`, and the validation checkpoint above.

The reviewed helper is committed as `b862c93`. It uses separate ordinary Hide,
Enter/open-empty-focused-chat and exact allowed-command steps. First Enter
may clear AFK only; a separately reviewed second Enter opened chat. Deferred
result intent pins destination/sequence/calculator before review, then computes
from a new authenticated receipt after review without relaxing age gates.
The old leading-slash focus assumption was rejected and retired.

The authoritative full helper gate passed: **539 .NET tests, 962 Python tests
(2 skipped), 110 Lua lifecycle/encoder checks, 22 existing shared Lua/C# cases,
two synthetic lab-bound Lua -> C# -> Lua guidance round trips**, Release
build/format, native smoke, deterministic replay and 685 relative links.
Evidence: `artifacts/validation/20261029T014842Z-76addab5/`, log
`artifacts/bidirectional-helper-final-gate-20261028.log`.

**Next useful increment:** one supervised manual movement checkpoint to verify
live result invalidation/recalculation, then independent Lab-1 reproduction.
One static Lab-2 case does not establish guidance across full-game restart,
second-lab delivery, routes, facing, camera projection or actions. Patch recovery
and direct Computer Use remain deferred.

**Two-lab hybrid roadmap — USER SCOPE UPDATE, OCTOBER 28:**
Joey authorized using **RIFT-Lab-1 and RIFT-Lab-2** for faster parallel
discovery and validation, superseding the earlier Lab-2-only restriction for
this work. The [saved combined prompt and roadmap](planning/bidirectional-hybrid-two-lab-roadmap.md)
defines complementary lab roles, separate identities/evidence/endpoints,
one input controller per lab, and the first useful demonstration: addon
coordinates -> external distance/direction calculation -> addon display.
The initial baseline/transport assessment is recorded in the feasibility document; current results and the next increment are above.
This update saves the plan; it does not claim a working return channel or
fresh Lab-1 validation. Existing game-input limits, patch-recovery and direct
Computer Use deferrals remain. Lab-2 Casting v0.4.0 acceptance is still pending.

**Casting HUD v0.4.0 — LAB-2 DEPLOYED/HASH-VERIFIED, LIVE INPUT CHECK PENDING:**
The dashboard and 20-choice/page ability picker now have draggable headers.
Main panel, picker and the separate RIFT-restricted Cast/Stop frames share one
viewport-clamped position. Valid positions persist in character evidence;
malformed saves fail safely and restoration waits for nonsecure game state and
valid viewport. The Header **Hide** button has raised contrast and foreground
layering after the user's v0.3.0 screenshot showed it too dark to read.
The original `/rr2cast` show-only slash handler now offers a color-coded CLI:
`help`, `status`, `info`, `show`, `hide`, `toggle`, `abilities`, `record`,
`position`, `move X Y`, and `reset`. Help explains the protected manual-click
requirement and that hostile-facing/LOS **remain UNVERIFIED**. No CLI command
casts, starts autoattack, automatically moves a character or retries a spell.
The TOC-driven title and once-per-load green-teal chat notice now say **0.4.0**.

**71 focused Casting tests and 904 repository-wide Python tests (2 skipped)
passed**, along with Lua 5.1 syntax and `git diff --check`; no C# source was
changed for this version. A guarded v0.4.0 deployment was installed **only in
RIFT-Lab-2**, after exact game process, VM identity, old-file, staged-file,
backup and source hash checks. Independent postflight matched all three
installed hashes, PID **2700**, and unchanged process start. The versioned
receipt is `artifacts/rr2-lab2-hud-deploy-20261028-07/`, run
`7c64061e50024a40be59e655e0f1e908`. Rollback was unnecessary; the verified
v0.3.0 guest backup remains. **No game input, reload or physical click was
sent.** Joey must type `/reloadui` in Lab 2 and check the drag handles, Hide,
`/rr2cast help`, picker position persistence and manual secure Cast/Stop
clicks. This deployment proves file installation, **not** runtime hit testing
or real secure click behavior. Resume from the
[October 28 Casting handoff](workflows/casting-handoff-2026-10-28.md), with
[controls and limitations](reference/casting-readout.md).

**Casting HUD v0.3.0 — PREVIOUS LAB-2 DEPLOYMENT/HASH-VERIFIED; TITLE SEEN IN USER SCREENSHOT:**
A professional two-column visual refresh replaces the mismatched glossy native
Cast/Stop buttons with flat restricted RIFT Frames styled consistently with the
other 40-unit controls. The 584 x 602 panel standardizes color, hierarchy,
spacing, typography and the 20-entry two-column picker; a protected action tray
remains separate from ordinary controls. **API READY** now names only verified
API-based gating. Distinct **FACING UNVERIFIED** and **LINE OF SIGHT
UNVERIFIED** chips prevent claims unsupported by the captured API evidence. The TOC-driven title and once-per-load colored chat notice report
**v0.3.0**. The last captured in-game documentation (from before the October 27 game
patch) provides XYZ but no general target-facing/yaw or hostile LOS flag; its
group-member-only `blocked` field does not prove generic hostile LOS. The
current build needs a fresh API evidence capture before implementing either.

All three addon files were installed **only in RIFT-Lab-2** after identity,
source/staging hash, verified guest backup and exact process checks. An
independent postflight verified the installed TOC/model/main SHA-256 under
`artifacts/rr2-lab2-hud-deploy-20261028-06/` (run
`17c9896ae6e642608adadda309b4f665`); PID **2700** and the exact
RIFT process epoch stayed unchanged. Rollback was unnecessary; no game input,
UI reload or live click verification occurred. **Joey must enter `/reloadui`**
and manually verify the title, chat notification, picker, Cast and Stop
clicks; an ensuing user screenshot confirmed the v0.3.0 title but showed Hide
too dim and did not establish chat notification or click dispatch. Source gates:
**61 focused Casting tests** and **894 Python tests (2 skipped) passed**;
no C# source changed in this increment. See
[the design and API constraints](reference/casting-readout.md).

**Casting HUD 0.2.4 — PREVIOUS DEPLOYMENT/HASH-VERIFIED IN RIFT-LAB-2;
POST-RELOAD CHECK SUPERSEDED BY v0.3.0:**
Version 0.2.3 added a TOC-derived version to the HUD title, once-per-load
teal-green General chat notification, foreground label layers and fail-closed
ability costs. A fresh read-only Lab-2 capture in
`artifacts/rr2-lab2-v023-readonly-capture-20261028-03/` **visibly confirms
`RR2 CASTING  v0.2.3` and readable HUD header/cards/secure-button row**.
The chat viewport did not contain the initialization message, and the
Abilities picker has not been opened in a reviewed screenshot.

A follow-up bug hunt found that restoring a previously selected ability
could throw when modern RIFT ability APIs were missing. Version **0.2.4**
guards lookup before `pcall` and checks nested ability/unit/time API tables
in the read model so saved load and subsequent updates fail closed.
The title and once-per-load colored chat notice automatically use 0.2.4.
The interaction remains manual-only; Cast/Stop secure-button protections
and historical combat ID provenance are unchanged.

All three 0.2.4 files were installed **only in RIFT-Lab-2** using cached
authenticated VMware Tools. Source, staging, installed and separate
postflight SHA-256 matched under
`artifacts/rr2-lab2-hud-deploy-20261028-05/`
(run `907ae3454c5f4de08dd087c6e3f3434d`).
Game PID 2700 and exact process epoch remained unchanged, input was
not sent, rollback was not required and a verified backup remains.
**Joey must run `/reloadui` after this 0.2.4 installation** and manually
open/check Abilities and observe the teal-green initialization notice.
A read-only screenshot can confirm visual layout, but not click interception.

**Repo-wide October 28 bug hunt:** parallel audits reviewed addon Lua,
native capture, reader/live state, desktop tooling and tests. Confirmed
issues fixed in source include VMware PowerShell argument limits, staged
XYZ execution without pre-creating its capture directory, truthful launcher
maintenance outcomes, safe fenced/paginated maintenance admission, an
exception-safe position-read gate, finite wall-motion math, bounded profile
file reads and incomplete native scout snapshot status.
Independent gates passed: 519 .NET tests, 892 Python tests (2 skipped; 59
focused Casting and 12 guest-launcher tests), 108 Lua checks + 22 real-Lua/C#
cases, Release build and formatting, native publish, deterministic CLI
replay, 637 relative links and diff whitespace. See the [full bug-hunt findings](validation/rr2-bughunt-2026-10-28.md).
The combined `scripts/validate.ps1` launcher was unavailable via Workbridge;
these were separate checks. Guest maintenance admission was subsequently
fenced, paginated and guarded against heartbeat-start failures. Remaining
follow-ups include typed-scout staging cleanup, maintenance lease budget,
stationary wall-contact semantics and live visual/picker qualification.

**Casting HUD 0.2.1 — PREVIOUSLY DEPLOYED TO LAB-2 (HISTORICAL):**
Replaced the dense one-text-block panel shown in Joey's screenshot with a readable
status header, separate target/ability fields, four metric cards, trial outcome,
24-per-page flat-button ability picker, and aligned restricted Cast/Stop controls.
Hide now hides the secure buttons too when out of protected combat; `/rr2cast`
restores the full interface. Exact-target dodge is visible without promoting it
to a damage hit. Raw capture, identity checks and manual-only macros are unchanged.
Full validation passed: 514 .NET tests, 866 Python tests (two skips), Lua/contracts,
format, published-native smoke and 636 links. Evidence:
`artifacts/validation/20261028T030141Z-6aa9d0b8/`.
On Oct 27 evening ET, installed all three 0.2.1 source files **only in RIFT-Lab-2**,
using cached authenticated VMware Tools. Source/guest SHA-256 matched independently
at installation and in a second postflight; unchanged model Lua included. Guest
RIFT PID 10672, start 2026-10-28T01:25:39Z, new executable SHA
`1935A05C9DB6D468E34E0055014A4A99C1B5AFCEB1695884E24600F5C20A4BE8`.
Previous files were hash-verified in a guest Public Documents backup; temporary
staging files were removed. Receipts: `artifacts/casting-lab2-ui-20261028-01/`.
That installation involved no game input, reload, restart or screenshot at
the time. An October 28 read-only capture later provided the 0.2.1
visual baseline. A subsequent 0.2.2 post-reload capture showed the new Cast
caption but revealed blank/dim labels, motivating 0.2.3 foreground layering.

**RIFT EXECUTABLE UPDATED — LAB-2 LUA SOURCE RECOVERED, NATIVE FIELDS PENDING:**
Lab-2 runs the October 27 `rift_x64.exe` with a new SHA-256. The current
RiftReader2.Live reader was staged separately; exact-process `inspect-native`,
64-byte module-header capture and 6,932-region native map succeeded. Old XYZ
and power profiles failed closed at runtime (exit 2, no stale reports).
**New:** Two time-separated 512 MiB bounded scans recovered four original
28,672-byte typed API snapshots. All four strict offline cross-run comparisons
reported `advanced-in-covered-scope`, stable player `u035400012DFEB5BC`,
sequence 14436/14437 -> 14545/14546, and Lua-source player position
**(7160.759765625, 821.2099609375, 3156.1499023438)**. The installed
Lab-2 API Probe 0.6.0 `validation.lua` matches its documented SHA. This is
fresh **Lua data**, not native XYZ, pointer stability or a movement test.
[Patch validation](validation/rift-lab2-patch-2026-10-27.md) and
[post-patch typed source proof](validation/lab2-typed-inline-postpatch-2026-10-27.md).
Read-only Lab-2 screenshot access was recovered for the 0.2.1 Casting HUD;
other addon behaviors and native-field semantics remain unverified.

**New-build native XYZ scout — 10 STRUCTURAL CANDIDATES, NO FIELD PROMOTION:**
`scout-values-native` in Lab-2 searched 256 MiB of high `MEM_PRIVATE` with
fresh Lua player X reference. It published 23 SHA-verified context snapshots;
19 still contained X on copy, and 10 had nearby float32 Y/Z exactly at
`X+4`/`X+8` within ±0.02 of the earlier Lua values. Five exact-epoch 76-byte
contexts reread later were byte-for-byte unchanged. A third typed API run
advanced the same player's sequence to **16731/16732** while Lua XYZ remained
stable; four more strict cross-run comparisons passed. Multiple copies and no
observed movement still block authoritative native-XYZ classification.
An attempted `vmrun -interactive` diagnostic failed before publication;
no screenshot or desktop control was established. See
[native XYZ candidate validation](validation/lab2-native-xyz-candidates-2026-10-27.md).

**Updated casting addon — DEPLOYED; RANGED-REACH HIT VERIFIED:**
Normal Chat worker preflight selected Light's Decree from the real API catalog;
the coordinator deployed matching addon hashes and used guarded helpers for two
separate 60s recordings. First attempt was dodged. After reviewing that evidence,
the second confirmed 402 Life damage on the exact selected dummy from a constant
5.179 derived coordinate distance, Power 100 -> 80 -> 100, and 12.006s effective
cooldown recovery. Other-dummy area hits were excluded; successful trial had no
autoattack events. The prior 0.2.0 panel was live-verified, not the 0.2.1 HUD. See the
[result and limitations](validation/casting-ranged-2026-10-26.md); export:
`artifacts/exports/casting-ranged-20261026-01/`. All input released, controller idle.
No source changes, full-game restart claim, health-loss test or patch recovery.
The later 0.2.1 addon displays exact-target dodge/avoidance distinctly;
raw evidence never promoted it to damage. Earlier undeployed notes below are history.

**Normal Chat worker workflow — TWO-WORKER TRIAL VERIFIED:**
An independent casting reviewer and workflow-doc writer ran concurrently through
Workbridge with separate file ownership. Both wrote local completion receipts;
the coordinator reviewed the results and guide diff. Casting review found no
concrete regression and passed 41 focused tests; live layout is still unverified.
The [worker recipe and task brief](workflows/workbridge.md) now use bounded inputs,
one writer per file, completed checks and a last-written result file, avoiding
dependence on browser final-response rendering. Evidence:
`artifacts/chat-workers-20261026-02/`. Documentation checks passed; no source or
live-game changes in this follow-up. No measured usage/speed saving is claimed.

**Casting range/timing readout — CHAT WORKER IMPLEMENTED, COORDINATOR VERIFIED:**
A normal Chat worker used Workbridge to add selected-ability API range min/max,
cast time and channel state to the existing panel. Missing/nonfinite numbers stay
unknown; only explicit zero cast time means instant. No additional API calls or
readiness/secure-casting changes. The coordinator reviewed the three-file patch;
full gate passed: 514 .NET tests, 861 Python passes/two skips (41 focused casting
tests), contracts, formatting, native smoke and 625 links. Evidence:
`artifacts/validation/20261026T055835Z-891717ad/`; worker record:
`artifacts/chat-worker-casting-20261026-01/`.
Not deployed or live-layout verified. Controls moved down 48 UI units: obtain
fresh screenshot targets before live clicks. Next: deploy the pending addon
increment and perform the separately scoped ranged-ability/cooldown test.
Patch recovery and health-loss testing remain deferred.

**Addon API reuse — IMPLEMENTED AND OFFLINE VALIDATED:**
Casting addon 0.2.0 uses the SpellDump batch List/Detail pattern and retains the
full known-ability inventory, with Cast-picker filtering kept separate. Independent
code informed by Rift Meter adds healing/overhealing outcomes and raw mitigation
fields; exact caster/ability/target IDs still gate each result. No third-party code
or libraries were imported. Offline replay preserves the prior 118-damage dummy
hit, seven events and two cooldown events. Full gate passed: 514 .NET tests,
858 Python passes/two skips (38 focused casting tests), contracts, formatting,
native publish smoke and 625 links. Evidence: `artifacts/validation/20261026T051331Z-5fd1d67f/`.
New healing/overhealing behavior is not live-qualified or deployed. No game input
was performed for this increment; patch recovery and health-loss testing stay deferred.

**Rift Meter review — COMBAT API REUSE:**
Inspected installed Rift Meter 1.2 source. It confirms modern combat `abilityNew`,
caster/target attribution, damage/healing and avoidance/mitigation events, plus
unit/pet owner lookup. Preserve raw events before its name fallback, pet merging,
combat-session filtering or display calculations. See the
[reuse findings](reference/riftmeter-api-reuse.md). No game input or addon changes.

**SpellDump review — API-FIRST ABILITY INVENTORY:**
Inspected both guest SpellDump implementations without changing them. Their
ability collection uses `Inspect.Ability.New.List()` plus one batch
`Inspect.Ability.New.Detail(ids)` call. SpellDump2 exposes range, costs, cast time,
channel/ground-target/stealth flags and descriptions; its offensive categories
are heuristics and must not replace the complete raw catalog. See the
[reuse findings](reference/spelldump-api-reuse.md). Next casting work should reuse
this catalog before further ability selection/testing. No additional game input.

**Casting readout — LIVE DUMMY HIT VERIFIED:**
The [detailed handoff and result](workflows/casting-handoff-2026-10-26.md) preserves
code, deployment, raw evidence, failed attempts and exact continuation steps.
A reviewed Aggressive Block click produced 118 damage to the selected Normal
Practice Dummy with exact player/target/modern ability IDs. The 60s capture has
565 samples: Power 100 -> 80 -> 100, health unchanged at 18208, effective cooldown 1.5s
with Begin/End separated by 1.514s. Out-of-range blocking and later melee readiness
were observed; explicit Stop autoattack ended follow-on attacks. Combat abilityNew
fixed the legacy-ID mismatch; names alone never qualify a hit. Files were hash
verified through cached-login VMware Tools. Raw result: `artifacts/casting-20261025-01/trial-evidence-04/`.
Full gate passed: 514 .NET tests, 849 Python passes/two skips, contracts, format,
native publish smoke and 619 links. Evidence: `artifacts/validation/20261026T045106Z-525cce97/`.
Final additional ID-conflict regression: focused casting suite 30/30 passed.
The narrow final guard is deployed as deploy-11; successful trial used deploy-10.
Export: `artifacts/exports/casting-dummy-20261026-01/` (report, JSON, CSV, evidence ZIP).
No casting restart, ranged/channel, moving-target or general facing/LOS claim.
Next practical increment: a separately scoped ranged ability/cooldown test.
Patch recovery and controlled player-health-loss tests remain deferred.

**Power normal interface/catalog — IMPLEMENTED AND LIVE VERIFIED:**
The [normal live JSON snapshot](reference/power-data-interface.md) now includes
independent `nativePower` values, exact identity, freshness and unavailable/expired
clearing. The 12-second guest run published 16 fresh 100/100 readings, then cleared
them on termination; Lua remained unavailable rather than inheriting native data.
The real Power catalog retains both tested sessions and supports meaning, locator
and one same-build restart. Standard discovery JSON/CSV exports work; unobserved
contexts and update survival remain unqualified. Full gate passed: 514 .NET tests,
820 Python passes/two skips. VMware Tools/cached login used; no game input or
network change. Evidence: `artifacts/power-interface-20261025-01/`.

**Power locator — LIVE AND FULL-GAME RESTART PASSED:**
The [exact-build Power reader](reference/native-power-locator.md) follows the
player resource objects and reconstructs the API's regeneration calculation.
One guarded Light's Balm click produced 120/120 complete native reads,
100 -> 83 -> 100, alongside Lua 100 -> 82 -> 88 -> 94 -> 100. Nearest readings
differed by at most 2 points within 0.212 seconds; 12 eligible clock-aligned
cross-checks matched exactly. Health and XYZ were unchanged. The prior float64
candidate is linked to a portrait UI heap and is not the locator. The separate
reader is deployed and hash verified through VMware Tools; cached login reused,
NAT unchanged. One normal full exit/relaunch changed PID 1224 -> 12076 and all
player/resource addresses; the unchanged locator reacquired without a Power
scan. Independent process-absence and old-identity rejection evidence is saved.
The second cast produced another 120/120 native reads and advancing Lua agreement
(maximum near-time residual 2; 14 clock-aligned cross-checks exact). A stale
controller binding blocked final cleanup; its normal reconnect recovered, and
the shared preflight now rejects that stale binding before input. V23 is ready,
disarmed/idle, no held input, queue clear. Evidence export:
`artifacts/exports/power-locator-and-restart-20261025-01/`.
The interface/catalog increment above completes the follow-up. Health-change,
patch recovery and HTTP work stay deferred.

**Guest launcher — DEPLOYED; TRANSFERS MEASURED:** The
[managed launcher and live results](validation/guest-agent-launcher-2026-10-25.md)
cover rejected bad hashes, clean agent replacement and a successful CLI repeat.
V23 and the managed guest agent are active; workflow configuration now points
to V23. RIFT and the VM were not restarted. All 12 VMware test copies verified:
512 KiB median about 1.7 seconds, 8 MiB about 5.7 seconds in either direction.
HTTP connectivity failed, so there is no HTTP speed comparison. NAT, firewall,
adapters and shared folders remain unchanged. Startup is registered, but fresh
Windows logon/reboot is untested. The full gate passed (487 .NET tests, 817
Python passes and two skips). Evidence is exported under
`artifacts/exports/guest-launcher-and-transfers-20261025-01/`.
Practical next field work remains resource
owner/provenance and a durable locator; health-change and patch recovery stay
deferred. Use the [launcher CLI](reference/guest-agent-launcher.md) for agent updates.

**Targeted spell click — DEPLOYED AND LIVE PASSED:** The new
[reviewed button-click helper](validation/targeted-click-2026-10-25.md) moved an
edge cursor into Light's Balm's slot 7, checked its position before pressing,
and delivered/released one click. Lua Power **100 → 81 → 87 → 100**, full health
and unchanged XYZ establish the live response. That test used V22 and the upgraded guest
agent; the managed-launcher checkpoint above supersedes its runtime. Full validation
passed; the 19-file evidence export verified. Final state is disarmed/idle,
no held inputs, clear queue. RIFT was not restarted. The previously responding
native address read zero during this baseline, so it is not reliable current
Power; owner/provenance remains the field-discovery follow-up. Health-change
testing, patch recovery and direct ChatGPT Computer Use remain deferred.

**Clean Power test — RESPONSE DEMONSTRATED:** The coordinated hands-off repeat
recorded one Light's Balm click inside slot 7, Lua **100 → 89 → 95 → 100**, and
a responding `float64` memory candidate **100 → 89 → 96 → 100**. Health stayed
18208/18208 and XYZ did not change. The initial latest-frame-only summary missed
the intermediate Lua values; all validated retained frames recover them. See
[the evidence and limitations](validation/power-test-2026-10-25.md).
Candidate `0x202DBECE9C8` is session-only; owner/provenance (including possible
addon copy), durable locator and restart qualification remain open. The
16-file export verified; final state is disarmed/idle/no held inputs, queue
clear. Input testing is finished. Health-change testing and patch recovery
remain deferred. No input blocker was enabled.

**Earlier Power experiment — interference-qualified observations:** One reviewed
Light's Balm click was followed by a healing effect, UI Power 88 and advancing
Lua Power 100 → 93 → 100; health stayed 18208. Four suspected native current-Power
values remained 100. A later click was recentered away from the hotbar and is
not a cast trial. Joey then reported using the in-game UI during testing; the
interference interval is unspecified, so do not call these exclusively controlled
runs. The clean repeat above supersedes that pending step. Evidence and the
interpretation amendment are at `artifacts/exports/power-live-20261025-01/`.
The subsequent large inline guest command caused a `vmrun` crash dialog;
staging and hashing the script, then using a short bootstrap, completed the
read-only baseline and two six-round captures. Root cause remains unconfirmed.

**Latest user direction:** Defer the health-change test. Identify the class,
resource and a suitable ability from Lua, and use the existing guarded helpers
for the bounded resource test. Health meaning/locator/restart qualification
therefore remains unfinished; do not provoke health loss. Patch recovery and
direct ChatGPT Computer Use remain deferred.

**Class/resource — LIVE IDENTIFIED:** Existing Lua identified Atank as a level
45 Warrior, role `tank`, with Power 100. Two independent captures contained
advancing player sequences; in-game ability tooltips independently name Power.
The earlier guarded preparation inspected tooltips and restored action bar 1
without activating an ability. Joey then placed Light's Balm in slot 7;
`resource-lua-20261025-01/slot7-confirm-01/` retained the placement. The clean
Power test above subsequently verified its tooltip and response. Health
changed-state qualification remains deferred.
See the [Lua/resource checkpoint](validation/xyz-goals-implementation-2026-10-25.md#lua-classresource-identification-and-deferred-health-test).
The 84-file export verified; final state was disarmed/idle/no held inputs and a
clear queue. Cached background guest login worked; interactive VMware launch
was separately rejected because that account is not the logged-in desktop user.

**Future interaction-addon consideration — user observation:** An in-game Lua
addon may help interactions, but this is a substantial separate effort requiring
accumulated RIFT-specific Lua/API documentation, restrictions and live evidence.
Do not assume an addon can cast or automate arbitrary interactions. Reuse the
existing addon knowledge and establish supported capabilities before proposing
implementation; this observation does not authorize a new automation subsystem.

**Goals 1–2 — LIVE DEMONSTRATED:** [Reusable workflow, real catalog and numeric scout](validation/xyz-goals-implementation-2026-10-25.md)
now have retained live proof. Repeatable run 04 reused the cached guest login
without prompting, verified 36 returned phase files, issued and released one
guarded 100 ms W pulse, and produced consistent native/Lua displacement. The
real catalog mechanically supports exact-build meaning, locator and the one
observed same-build full-game restart. Health and resource/power changed-state
discovery remain open; patch survival remains unqualified and deferred.

**Health seed — LIVE CANDIDATES:** The separately deployed numeric scout read
its 1 GiB allowance in about 16 seconds and retained 41 matches, with no read
holes. Three promising health/power-shaped blocks now have a verified **252-byte**
targeted reread, so the next test does not need another broad scan. Evidence:
`artifacts/validation/health-scout-20261025-02/`. These are candidate session
addresses; health/resource changes, meanings, durable locators and their full
game restart checks remain unproved. Health-change testing is now deferred;
class/resource identification is complete, and a safe ability test remains next.

**Paired capture ready; one candidate rejected:** Three fresh Lua/native rounds
showed one block no longer matched unchanged Lua health/power. Two blocks remain
plausible; the next native request is just **168 bytes**. The paired-capture
export, original failed narrow Lua search and negative candidate evidence are
retained under the same health-scout directory. The next step requires an
actual resource change, not more unchanged scans; health changes are deferred.

**Remaining goals:** [Current practical roadmap](planning/implementation-roadmap.md#remaining-practical-goals--refreshed-october-25-2026)
now separates completed XYZ interface/restart/movement, reusable workflow and
real catalog work from the remaining sequence: health, then resource/power.
Another XYZ restart is a confidence follow-up, not a repeated
acceptance blocker. Patch recovery stays deferred; optional Courier deployment
is not required while authenticated CLI transfers meet the need.

**Latest live result — GUARDED MOVEMENT PASSED:** [Helper-driven XYZ displacement](validation/xyz-guarded-displacement-2026-10-25.md)
used one requested 100 ms W pulse through the existing V21 controller, with
recorded key-down/key-up and successful release. Native/Lua distance was
**0.61293 / 0.61388 units**, maximum per-axis displacement residual **0.00415**
(limit 0.04); 9/9 Lua comparisons advanced and 38 returned files verified. Final
status was disarmed/idle/no held inputs, sole controller, clean access queue;
temporary guest credentials were not saved. AGENTS now distinguishes deferred
ChatGPT Computer Use from the separately authorized guarded helpers. Reuse this
working CLI-plus-helper path; patch recovery remains deferred.

**Newest live result — DISPLACEMENT PASSED:** [CLI collection and native/Lua comparison](validation/xyz-cli-displacement-2026-10-25.md)
reused the installed reader through authenticated VMware guest commands and file
copies. User-reported manual movement produced **2.03814 native / 2.03196 Lua game
units**, maximum per-axis displacement residual **0.00635** (gate 0.04), with
native/Lua acquisitions about **0.3 seconds apart** at each endpoint. All six
native samples completed, four cross-phase Lua comparisons advanced, and all 34
returned originals verified. Temporary guest credentials were not saved; the
session closed normally, V21 remained sole owner, and final status was idle with
no held inputs. No new game restart, automated movement or patch recovery occurred.

**Working preference — USER DECISION:** Prioritize practical, reliable results
with small changes and proportional checks. Reuse the existing workflow and move
to actual use; avoid further infrastructure or documentation layers without a
concrete need. Essential identity, freshness and controller protections remain.

**Newest repeatable XYZ result — LIVE PASSED:** [Repeatable workflow](reference/xyz-live-workflow.md)
run 04 returned `candidate-motion-consistent`: **0.665936 native / 0.673551
Lua units**, maximum per-axis displacement residual **0.0078125**, all **6/6**
cross-phase comparisons advancing. Baseline/after transfers verified **19 + 17**
original files. The cached login established in run 02 was reused without a
prompt; no credentials entered project files. Final state was foreground,
disarmed, idle and no inputs held. Verified export: **63 files**, 1,712,950
bytes, SHA-256 `7C68EDED513C16981F49D54B0C6813F1AEE939CF5D35EBED778247AEC5F85FB6`.

**Newest XYZ workflow result — OFFLINE:** [Reusable preparation, archive verification and panel export](validation/xyz-workflow-tools-2026-10-25.md)
prepared the pinned corrected reader locally, recovered both retained guest ZIPs
with their original 260/357 files, and exported audited sessions with the initial
48 findings preserved and the corrected trial clean. No guest deployment,
transfer, VM action or new restart occurred. Media/Courier/live transfer-service
generalization remains separate; patch recovery and direct guest Computer Use
remain deferred. [Commands and scope](reference/xyz-workflow-tools.md).

**XYZ workflow follow-up:** Added a [reusable saved-session audit](workflows/xyz-collection.md).
Both retained panel trials replayed: the initial trial correctly reports its 48
live subnormal leaks; the corrected trial passes with 59 raw startup observations
withheld and zero live leaks. This is offline evidence review, not another live
restart. Local preparation/verification/export commands are now available above; patch
recovery and direct in-guest Computer Use remain deferred.

**Current interaction policy — USER DECISION:** Defer ChatGPT Computer Use for
direct RIFT interaction inside VMware until Joey explicitly resumes it. Do not
prioritize further troubleshooting or retesting of that path. Use the verified
CLI workflow for applicable VM management; existing live-input scope and guards
still apply. This policy update performs no VM or game interaction.

**Newest interface result — PASSED:** [Corrected Start / Read / Stop window survived full game exit/relaunch](validation/position-panel-corrected-restart-2026-10-25.md). Fix `8e94c5b` passed **469 .NET, 669 Python, 108 Lua, 22 Lua/C#** and the full gate. New guest installation, actual buttons and normal RIFT **11712 → 1224** restart passed. All **59** subnormal startup reports were retained but withheld from live presentation; the same panel then produced **181** correct readings without another Start. Independent **3/3 before + 3/3 after**, raw float32 agreement, absence and old-epoch rejection passed. All **356** declared original hashes verified. Original media restored through authenticated CLI; V21 **PID 73252** independently ready/connected, sole console, guest disarmed/idle/no held inputs, queue clean, transfer port closed. Game was not foreground at final status. Refresh identities before further input. Portable results: `artifacts/exports/xyz-interface-restart-20261025-02.zip`. Patch recovery stays deferred.

**Earlier interface checkpoint:** [Actual host Read / Start / Stop buttons passed; guest restart validation in progress](validation/position-panel-live-progress-2026-10-25.md). Computer Use now works; the earlier permission refusal is historical. Production code `8a9f894` passed the full **465 .NET, 669 Python, 108 Lua and 22 Lua/C#** gate. V20 exited normally at **13:15:23 UTC**, V21 is prepared but unstarted, and the queue is quarantined for exclusive maintenance. Guarded guest-console clicks/keys are explicitly authorized. After VMware's settings dialog closed, guest File Explorer still showed the old `RR2_FIELDS` disc; manual Browse selection of the pinned ISO is pending. No new guest install or game restart has been performed. Refresh actual ownership on resume. Patch recovery stays deferred.

**Earlier sampler restart checkpoint:** [October 25 normal RIFT restart, unchanged-profile XYZ reacquisition, stale/absent-process rejection and fresh Lua comparison](validation/native-xyz-restart-2026-10-25.md). The deployed reader is live-proven across this **one same-build game restart**, following the [earlier movement trial](validation/native-xyz-sampler-live-2026-10-25.md). Current priority: durable collection across full game exit and relaunch; patch/update recovery is **deferred until Joey explicitly resumes it**, not the automatic next task. See the [accepted durability policy](decisions/0008-full-game-restart-durability.md). The [earlier handoff](handoff-2026-10-25-native-xyz-sampler.md) preserves the operating workflow; its pending-deployment and old-owner statements are historical.

**Results exported:** [portable October 25 evidence package and report](validation/native-xyz-results-export-2026-10-25.md), with four hash-pinned discovery records (JSON/CSV/JSONL), offline explorer, raw guest archives, exact restart replay evidence and payload checksums. Both original process epochs and candidate-only limitations are preserved. Output: `artifacts/exports/xyz-live-and-restart-20261025-01.zip`.

## October 25: Durable restart policy — USER DECISION

- **Restart means fully exiting RIFT, confirming the old process has ended, then
  launching the game again and reacquiring fresh process/start/owner identity.**
  Addon reload, character relog, or reader restart alone does not satisfy this.
  VM/host restarts are separate validation scopes.
- Preserve reusable build-specific locating recipes and evidence; resolve current
  addresses on each run, reject absent/stale processes, and never substitute old
  coordinates for fresh data. The existing October 25 evidence establishes one
  observed full game exit/relaunch on the same build.
- Patch recovery is deferred until explicitly resumed. Exact executable SHA
  guards remain in force; a changed build fails closed. Semantic qualification
  and the limits of the observed restart case remain explicit.
- Policy is recorded in AGENTS, the brief, roadmap, handoff and
  [ADR 0008](decisions/0008-full-game-restart-durability.md). No new live trial is
  implied by this documentation update.

## October 25: Normal game restart and XYZ reacquisition — LIVE PASSED

- Used normal RIFT **Exit Game**, its countdown, Glyph **Play** and Atank's world-entry **Play**. RIFT PID **6940** / ticks **639284177321390013** exited; new PID **9704** / ticks **639285237698112372** started **11:16:09.8112372 UTC**, with unchanged game executable SHA. VMware was not restarted.
- The exact deployed sampler/profile were unchanged and guest-hash checked. A fresh **3/3** baseline preceded exit; absent-game sampling returned **exit 2**, zero game processes and no report. After world entry, automatic discovery/re-resolution completed **5/5** samples, then **3/3** beside independent evidence. Owner changed **0x211D37C0010 → 0x1D610AC0010**. The old-PID request was separately rejected, **exit 2/no report**.
- Two bounded new-process Lua scan/copy passes retained byte-limit partial coverage and **six complete original snapshots**. All **9/9** strict C# pairings advanced; selected Lua **733 → 1125**, same player. Two independently retained native owner reads agreed with Lua within **0.0025 units per axis**, with **71.106/80.122-second** acquisition lags. Final sampler readings also matched within **0.00224 units**, all under the explicit 180-second/0.02-unit acceptance bounds.
- **Recovered owner at checkpoint:** independent **V20 PID 56804**, session 2, `inJob=false`, authenticated ready/connected, sole console owner, running supervisor, new game PID 9704 foreground, guest disarmed/not busy/no held inputs, canonical queue clean, transfer port 8765 closed. Target epoch changed; VM epoch remained unchanged. Always refresh these dated identities on resume.
- Exact ZIP/receipts, baseline and rejection originals, snapshots, pointer bytes, all comparison diagnostics and replay summary are preserved in ignored `artifacts/update-recovery-20261023-01/xyz-restart-oct25-01/`. See the [restart evidence record](validation/native-xyz-restart-2026-10-25.md). One observed same-build restart is established; patch recovery, loading-state semantics and semantic catalog qualification are separate.
- **Fresh full gate:** PowerShell 7.6.8, **exit 0 at 2026-10-25T11:36:43Z**: **450 .NET, 669 Python, 108 Lua, 22 Lua/C# contracts**, native publish/smoke, replay, formatting and **518 links**. Evidence `artifacts/validation/20261025T113542Z-6f8b2b3c`. Actual selected Lua/native outputs also replayed byte-identically. Only tracked documentation changed in this restart pass.

## October 25: Guest XYZ deployment and bounded movement comparison — LIVE PASSED

- Installed the exact SHA-pinned sampler and profile into new guest `C:\RIFT_TRANSFER\RR2-XYZ-oct25-02\`; both guest size/hash gates passed and the initial smoke completed **3/3**, exit **0**. Prior installation and historical SHA-pinned transfer scripts were preserved.
- An independent finite native feed completed **30/30** reads from **10:49:52–10:50:55 UTC**, spanning exactly one reviewed access-queued **100 ms W** pulse at **10:50:35 UTC**. Key-down/up, successful release and no target loss are recorded. Sample 21 was the first changed sample; native displacement was **0.6473471 units**, with no stale/failed reads and empty stderr.
- The original broad typed scout hit its existing 32,768-region limit, and a saved-string narrow read later contained no frames. Both failures are retained. Explicit **13,697,024-byte** captures of a freshly evidenced readable Lua heap range succeeded without changing code or limits. Strict C# inspection verified independently advancing same-player Lua sequences **206626 → 207242**.
- Native and Lua before/after acquisition differences were **8.318/8.492 seconds**. All endpoint axes agreed within **0.0025 units** and displacement residuals within **0.0035 units**. The unchanged reviewer returned **candidate-motion-consistent**, retaining its **candidate-only** qualification; source/API observations remain distinct from native memory and derived changes.
- **Recovered owner at checkpoint:** independent **V19 PID 67508**, signed-in session 2, `inJob=false`, exclusive console, authenticated ready/connected supervisor, same RIFT PID **6940**/build and VMware PID **38044**/epoch, game foreground, guest disarmed/not busy/no held inputs. One-use transfer port **8765** closed. Refresh ownership rather than reuse these PIDs on resume.
- Full originals, claims/uploads, action timeline, negative evidence and hashes: ignored `artifacts/update-recovery-20261023-01/xyz-live-oct25-02/`. See the [live validation record](validation/native-xyz-sampler-live-2026-10-25.md). No new restart/patch trial, fully synchronized Lua stream or field-catalog promotion is claimed.
- **Fresh full gate:** PowerShell 7.6.8 `scripts/validate.ps1`, **exit 0 at 2026-10-25T11:00:09Z**: **450 .NET, 669 Python, 108 Lua, 22 Lua/C# contracts**, native publish/synthetic smoke, replay, formatting and **510 links**. Evidence `artifacts/validation/20261025T105909Z-de2d4c8b`. Two test-only executor assumptions were repaired (bounded disposable-process startup and supported PowerShell selection); deployed production code/settings were unchanged.

## Earlier October 25 checkpoint: Known-build XYZ direct sampler — host preparation

- **Reuse-first operational path:** The new Windows Live `sample-position` command consumes a small strict `native-position-profile/1` JSON recipe pinned to the October 24 RIFT executable SHA **7C356C9DDE9E12FCBFF3C08D953B0630B48B1510A0FFB36E4EC164606E7B17BD**, root RVA **0x32E0200**, and owner float32 offsets **+0x320/+0x324/+0x328**. It discovers exactly one fresh `rift_x64` PID, opens a read-only exact-build session, re-resolves the chain per sample without heap/Lua rescanning, and refuses stale/wrong-build identity. Bounds: 1–30 reads, 0–2000 ms post-read interval, at most 60 seconds scheduled delays.
- **Honest, immediate consumption:** Each sample emits one compact JSON line as soon as it completes, including explicit unavailable/nonfinite states; the final line summarizes the run. A separate no-overwrite `native-position-samples/1` report retains native owner session address, terminal-byte SHA, actual timestamps, XYZ when finite, and failure status. The report remains **candidate-only-not-motion-or-update-qualified**; the direct reader neither promotes catalog truth nor proves game behavior or future patch applicability. [Usage and limits](reference/known-position-sampling.md).
- **Read-only candidate change hints:** Consecutive complete samples now include per-axis deltas, Euclidean distance, and monotonic time since the previous read. The report summarizes 0.1-unit significant native candidate change, first/last displacement, maximum excursion and largest step; tiny jitter and return-to-origin are covered. This is not proof of player movement, and a failed read never reuses stale XYZ.
- **Real host verification:** Nine focused .NET 10 tests pass (known build, changing XYZ, profile hashing/schema, wrong build, identity invalidation, failed reads, nonfinite values, live sample callback and motion-hint negative cases), and the Windows Live `--help` smoke lists the command. Latest PowerShell **7.6.8** full gate exited **0 at 2026-10-25T09:36:44Z**: **450 .NET tests** (311 core + 139 Live), **669 Python**, 108 Lua, 22 Lua→C# contracts, published-native synthetic-host smoke, formatting, and **502 documentation links**; evidence `artifacts/validation/20261025T093540Z-12ff745f`.
- **Bounded guest delivery prepared, NOT executed:** New isolated `scripts/serve_guest_position_sampler.py` reuses the original one-use HTTP handler **without modifying its historically SHA-pinned server source** (an initial change was reverted after the full suite correctly rejected it). Exact `executable` 74,349,475-byte validated publish SHA **5CA4A6EA9B8904C4987315AA2AE287B3F32B4BB8ED27F5BA951D4D704682C07B**, and `profile` 395-byte JSON SHA **FFA948C24170070F7A0E7A986273BEF7E0774D953DFEA4ECABB14112FCCF88C8**, have distinct fixed routes, signed-in one-use serving, exact guest IP and ignored receipt destination. Both no-listener CLI preflights and **34/34** focused new+legacy+recovery tests passed; no listener, guest download, process read or VM input was started. The **entire final validation gate passed**.
- **Explicit live boundary:** The new sampler has **not** been installed or run against the RIFT-Lab guest yet. Fresh authenticated **read-only** status at **2026-10-25T08:41:30Z** found unchanged RIFT PID **6940**, start ticks **639284177321390013**, matching executable SHA, game foreground, no held keys, V16 controller exclusive and healthy; no competing console was opened. Next: guarded exact-epoch publish/guest smoke, then near-time motion evidence via the existing [V17 offline reviewer](reference/native-motion-pair-review.md). Automatic cross-patch locator rediscovery remains separate.

## October 24: Evidence-preserving discovery compilation and offline explorer — NO VM INPUT

- **Finalized plan and implementation:** D0 [bounded compilation roadmap](planning/discovery-compilation-roadmap.md) commit `d62cbc3`, D1/D2 compiler/filter/sort/JSON+CSV+JSONL commit `0f31cf6`. Strict explicit SHA/byte-pinned source manifest, honest per-row qualifications, stable filters/sorts, deterministic results, and never-overwrite output. The self-contained `scripts/discovery_explorer.html` previews a user-chosen JSON compilation in a browser with search, header sorting, categorical filters, evidence inspection, pagination, and local filtered downloads. See [usage contract](reference/discovery-compilation.md) and [ADR 0007](decisions/0007-discovery-compilation-views.md).
- **Actual historical RIFT input replay, read-only:** One V15/V16 advancing-typed-source original and one native pointer review original were pinned in an ignored local manifest, compiled to two distinct rows with separate source hashes and epochs. Typed row remains `advanced-in-covered-scope` / source-only; native row remains `candidate-compatible` / **not synchronized or motion-qualified**. This run did not contact VMware, start a host listener, read the game process, or alter V16 console ownership. [Evidence and limitations](validation/discovery-compilation-2026-10-24.md).

- **Actual local Chrome UI proof and final gate:** Independent headless Chrome loaded **6 synthetic** and **2 previously retained real RIFT** rows via the local file picker; status/SHA filter, precise UTC sort, CSV and JSON filtered downloads passed (jobs `rr2-disc-d4-browser-real-01`, `rr2-disc-d4-browser-live-evidence-01`). The full PowerShell 7.6.8 `scripts/validate.ps1` gate then finished **exit 0 at 2026-10-25T01:51:18Z**, **441 .NET**, **660 Python**, 108 Lua, 22 Lua→C# contracts, published-native smoke, formatting, 490 links. Evidence `artifacts/validation/20261025T015017Z-106b7fd1`. [Full proof](validation/discovery-compilation-2026-10-24.md); human visual/accessibility review remains separate.

## October 24: V17 host-only motion comparator and safe successor STAGED — NO VM INPUT

- **Fresh V16 read-only proof:** At **2026-10-25T00:25:38Z**, the authenticated owner remained ready/connected, RIFT foreground PID **6940**/exact build, VMware PID **38044**/same epoch, no held keys, guest disarmed, supervisor running and console exclusively reserved. The no-overwrite **V16→V17 same-epoch handover** prepared plan and launcher at **00:26:31Z** using the existing clean queue; **no V16 STOP marker, VM console access, game input or V17 launch** was performed.
- **New moving-XYZ offline reviewer:** `scripts/review_native_motion_pair.py` consumes strict advancing typed Lua before/after plus two exact-epoch original native pointer reports. It checks SHA pins, root/owner bytes, player identity, independent snapshots, nonoverlapping chronology, **unrounded at-most-180-second pair lag**, 0.02-unit endpoint tolerance and 0.1-unit minimum source displacement. Status is `candidate-motion-consistent`, `candidate-motion-disagrees`, or `insufficient-source-motion`, always **candidate-only** without stimulus/clock-skew proof. **17/17 focused safety tests** pass, including a real V16 original negative control and direct CLI. The full PowerShell 7.6.8 gate then passed exit **0 at 2026-10-25T00:34:39Z**: **660 Python**, **432 .NET**, 108 Lua, 22 Lua→C# cases, native publish/replay/format, **471 links**; evidence `artifacts/validation/20261025T003336Z-def5acac`. No new actual movement claim. [V17 evidence contract and safe multi-owner sequence](reference/native-motion-pair-review.md).

## October 24: FIRST LIVE current-epoch native XYZ — TWO ORIGINALS MATCH, V16 RECOVERED

- **Actual game-memory result:** Normal V15 STOP and quarantined queue preceded 33 bounded exact-PID read-only guest PowerShell commands. Two independently saved pointer reports (113.116609 seconds apart) resolved main-module RVA **0x32E0200**, owner **0x211D37C0010**, and owner offsets **+0x320/+0x324/+0x328** to identical native XYZ **(7461.19921875, 863.8524169921875, 2977.061767578125)**. Guest screenshots showed **EXE_GATE=True**, both native command exit codes **0**, and **PTR_A_GATE=True/PTR_B_GATE=True**. No movement or process writes.
- **Real original-byte proof and independent reviewer:** Separate signed-in session-2, out-of-job one-use claim/upload services cryptographically bound guest **192.168.56.128**, same game/build/bundle epoch, declared SHA and actual transferred **3,135-byte** ZIP (SHA **1BD407E20FC7ACFD2691D30BFFCA2E534870491FE40D9F933275B6CE9257B3E3**). Exact three original members recovered, source-linked native/Lua reviewer returned **candidate-compatible**, each axis delta under **0.0025** versus qualified advancing Lua. **Qualification stays candidate-only-not-synchronized** because the source frame was about 2.4 hours older and no controlled movement was performed. [Full original hashes, times, values, scope and limitations](validation/native-pointer-xyz-first-live-2026-10-24.md).
- **Safe restored owner:** Verified guest-shell close restored RIFT foreground, both one-use services and port 8765 are closed, and independent **V16 PID 28496** (Windows session 2, not in a job) is authenticated ready/connected with supervisor running and exclusive VM console ownership. Exact RIFT PID **6940** / VMware PID **38044** remain unchanged; guest disarmed, no held keys, canonical queue unblocked/unheld with fresh cleanup receipt. V16 is now the live owner. **Do not access its console concurrently.** Next gate: prepare a new guarded handoff for near-time advancing Lua + supervised bounded movement/native before-after comparison.
- **Validated and repeatable:** Strict reviewer was replayed on the actual guest ZIP through its direct CLI; all five output files were byte-identical in separate no-overwrite directories. Windows Python/PowerShell subprocess and authentic-receipt test isolation problems were corrected in test harnesses. The authoritative PowerShell 7.6.8 `scripts/validate.ps1` now discovers all Python tests: **643/643 Python**, **432/432 .NET 10**, 108 Lua lifecycle/encoder, 22 Lua→C# contracts, published-native smoke, deterministic replay, format, **468 links**. Exit 0 at **2026-10-25T00:24:06Z**, evidence `artifacts/validation/20261025T002307Z-755c5bd7`.

## October 24: V16 guarded native XYZ guest trial, dual one-use services and abort path — HISTORICAL HOST PREPARATION

- **Guest operation prepared:** New `scripts/run_guest_pointer_trial.py` assembles 33 exact-epoch, serial read-only PowerShell actions (+bootstrap, success-close or abort). Each transport command is regenerated and matched to its canonical pinned source; the previous action receipt must match the exact command SHA, stage, VM identity and request SHA, with no false guest-completion claim. The actual 33 commands passed Windows PowerShell 5.1 AST syntax parsing, **33/33, no commands executed**. The installed guest executable, 816-byte pointer request and both complete native resolutions are independently gated before ZIP packaging.
- **Independent service ownership:** `scripts/run_guest_pointer_service.py` reuses separate, fixed-IP one-use SHA/size claim and content-matched ZIP upload services on port 8765. The guest POST gates require the actual Windows listener PID and process start identity, not just a startup receipt; claim/upload phases cannot overlap. An incorrect claim-server source SHA pin was detected by the first offline preview and corrected before any listener. New `--abort` requires no live service/port, a verified PowerShell screenshot and canonical guest authority; it records failure without pretending a ZIP was received. **14/14 focused safety tests and 642/642 full Python tests passed**, plus Python compilation, Git diff check and the 33-command PowerShell AST gate.
- **Fresh read-only live preflight at 22:41:02 UTC:** V15 exclusively owns console and remains authenticated ready/connected; guest RIFT PID **6940**, exact start ticks/build, VMware PID **38044**/log epoch unchanged, game foreground, guest disarmed/no keys held. **No V15 STOP, VNC/guest interaction, native pointer reports or V16 startup yet.** [Exact physical sequence, abort/recovery and evidence gates](validation/current-epoch-pointer-v16-preflight-2026-10-24.md).

## October 24: V16 native XYZ pointer ZIP transfer host-proven — NO GUEST ACTION

- **Pointer originals transfer pathway now host-proven:** Extended the existing guest ZIP SHA claim and one-use content-pinned receiver with a distinct native-pointer route, preserving old inline/map defaults. New scripts/verify_pointer_zip_archive.py requires the exact three-file ZIP, verifies both process/guest/bundle/receipt identities and actual archive-member bytes, runs the strict native-vs-Lua reviewer and publishes no-overwrite originals/derivation. **52/52 focused archive/transport tests passed (including legacy compatibility)**. No new listener/guest access yet. [V16 complete staged gateway](validation/current-epoch-pointer-v16-preflight-2026-10-24.md).

## October 24: V16 native XYZ pointer gate staged — HOST PREPARATION ONLY

- **Current read-only owner/status:** V15 PID 27856 remains authenticated ready, guest disarmed/no keys held, RIFT foreground PID 6940/ticks 639284177321390013, VMware epoch unchanged (read-only host status 22:00:47 UTC). Canonical same-epoch V15→V16 successor plan/launcher was prepared safely (22:01:28 UTC), but **V15 STOP not requested and V16 NOT launched**.
- **Two precise native pointer requests staged:** Existing guest PowerShell planner generated two separate 10-step no-overwrite plans with the same SHA-pinned exact-game request C6B90D59DCF472E50DCEEAE6992AED98446754D466AE2AFA1AE9510EFD5BE9EE. Each follows root RVA 0x32E0200 once, reads 816 bytes to include offsets +0x320/+0x324/+0x328, and caps execution at 5 seconds. They have NOT run in the guest.
- **Native comparison reviewer implemented:** New scripts/review_current_pointer_xyz.py verifies both complete pointer reports, exact root/byte-level pointer hops, process/build/epoch, qualified stationary advancing Lua source and SHA, temporal separation and XYZ float32 differences. Synthetic focused 10 tests passed; it also accepted the actual source comparison SHA CF353BD49E6D5D7FFC810C6C8C3AF8C049D26B10F2F9700257DEBBC9486274D5. **Still missing: two real pointer originals, guest SHA-pinned transfer and actual native/Lua agreement.** [Full V16 native XYZ preparation and safe next sequence](validation/current-epoch-pointer-v16-preflight-2026-10-24.md).

## October 24: post-live guest transfer completion hardening — HOST ONLY

- The successful real 74,254,755-byte guest download took approximately 167 seconds, beyond the earlier fixed screenshot delay. The guarded guest stepper now expressly marks every step receipt as a completed console action, not verified guest-command completion. After the download command, step 4 and later require distinct one-use independent service owner/exit receipts and the genuine exact-peer, exact-route, full-byte, correct-SHA delivered sender event. Step 30 and later require the completed guest ZIP claim before upload.
- The new guard passed against the retained actual delivered sender event (read-only, V15 untouched), plus 25/25 focused fail-closed tests covering missing/partial transfers, mismatched PID, VM epoch, SHA and guest IP. The full Python suite passed 598/598, compileall passed. A service test was isolated from now-existing real claim artifacts so it remains repeatable. This was applied after the real capture; it does not retroactively prove guest-command completion in the old receipts. V15 still exclusively owns the VM; no fresh guest input was generated.

## October 24: FIRST LIVE same-scan RIFT captures — advancing Lua producer frames QUALIFIED

- **Live game capture and provenance:** Two exact-PID/build read-only 512 MiB scan-and-immediate-copy runs executed with the SHA-pinned new V2 guest CLI after a normal V14 STOP/exclusive maintenance. Run 01 found **3 prefixes/2 complete copied snapshots**; Run 02 **5 prefixes/4 complete copied snapshots**. Both correctly partial by byte cap, zero holes. Guest returned a **90,878-byte** ZIP, SHA **26D5DF797ADDC263B8A8D0DECEB8A856B8708326F1CD36B7700D5A5BC4CD8D58**; separate exact guest hash/length claim and actual content-addressed upload matched. The strict offline verifier accepted both receipts and preserved **6 original snapshots/272,936 JSON bytes**, proof SHA **C98EE8C8619F315A2F90EDBDCBB1BAA3BCA4ED6A209977993493287443E5568**.
- **Breakthrough C# strict wire result:** Independent **2 × 4 = 8** cross-run comparisons found **6 statuses advanced-in-covered-scope**, two appropriately blocked stale pairs. Freshest same-player unit **u035400012FA2D207** advanced producer sequence **112332→112588** and frame clock **56728.363→56858.117** while Lua XYZ remained **(7461.20, 863.85, 2977.06)**. Native XYZ comparison and movement **not yet qualified**. A stale valid frame at 0xD8ACDB0 was negative control; old binary-followed 0xD3DB230 prefix correctly declined. Source evidence scoped to 512 MiB per run, not whole-process.
- **Restored operational owner:** V14 exited normally, one-use transport listeners shut down, guest PowerShell exited. SHA-pinned **V15 PID 27856**, independent Windows session 2, inJob=false, authenticated ready/disarmed at **21:42:44 UTC**, RIFT foreground, exact unchanged game+VM epoch, clean queue. **V15 now owns the VM; no concurrent console access.** [Complete first live original hashes, advancing pair matrix and guarded V15 recovery](validation/typed-inline-first-live-six-snapshots-2026-10-24.md). Next engineering gate: independently validate live native XYZ for this source-qualified Lua position; guard future console transitions with the new receipt boundary.

## October 24: guarded V14 → V15 typed-inline guest trial prepared, foreground restored — HOST ONLY

- **Fresh owner check:** V14 authenticated and ready, game PID **6940** / exact 64-bit start/build unchanged, VM epoch unchanged, queue unheld/unblocked/0 pending. Joey corrected a VMware dialog stealing focus; a renewed read-only observation at **21:08:34 UTC** confirmed **RIFT foreground=true**. V14 still owns exclusive console, with **no STOP, bundle transfer or new guest memory scan**.
- **Ready for serial maintenance:** New `scripts/run_guest_inline_trial.py` creates 31 bounded, individually receipted guest PowerShell commands guarded by V14 normal exit, blocked/unheld queue, exact V15 VM epoch, screenshot-gated shell and request/bundle SHA. New `scripts/run_guest_inline_service.py` restricts independent one-use download → ZIP hash claim → exact-hash upload to signed-in Windows `pythonw.exe`, exact guest IP and mutually exclusive phase receipts. **20/20** focused host tests passed; real PowerShell ZIP format rechecked byte-identically. Fixed a would-be **64-bit start-tick precision loss** in initial request construction *before use*. [Strict operational handoff](validation/typed-inline-v15-guarded-sequence-host-2026-10-24.md).

## October 24: closed guest ZIP checksum/receipt gap — HOST LOOPBACK VERIFIED

- **One-use receiver reuse:** New bounded guest ZIP declaration receives only fixed-IP, exact-epoch **SHA + byte count**; existing one-use exact-digest ZIP upload receiver is unchanged. The archive verifier now binds *both* original receipts to actual ZIP SHA/length, path, guest peer, game process and bundle before publishing; it refuses mismatches and marks host fixtures separately. No new VM listener opened.
- **Proven host path:** Actual loopback claim → original ZIP upload → exact-receipt crosscheck → eight recovered originals passes. New claim tests 9, added receipt-crosscheck tests 2, combined 24 focused pass; full Python **573/573** pass. Normal no-listener Windows preflight pinned latest-known game/build and reported guestZipReceived=false. [Strict claim and transport proof](validation/typed-inline-zip-claim-host-2026-10-24.md).

## October 24: TWO native self-process captures archived and recovered — full host path proved

- **Actual host execution:** The published single-file V2 capture ran **twice** against a controlled live Windows test-process allocation, each copying seven 4 KiB pages byte-for-byte. A real PowerShell ZIP archived both distinct reports. New bounded host verifier rechecked exact archive/game/bundle/provenance/chunk hashes and restored **8 originals / 92,272 bytes** with a no-overwrite receipt. ZIP **7,575 bytes**, SHA **A5CE12ECD37AADD90CBB6D210C9A719A5B5B263ACD672B5BB9890159CFD71A7A**.
- **Strict independent diagnostic:** C# inspect-typed-wire opened both recovered complete snapshots and correctly returned **blocked: incomplete-typed-fragment-in-covered-scope** for the deliberate test-only prefix. Focused archive tests **13/13**, full Python **562/562**, diff check pass. **This is a test-process proof, not in-game Lua/XYZ.** No VM interaction, V14 STOP or guest file upload. [Two-run archived evidence and live gate](validation/typed-inline-archive-two-run-host-2026-10-24.md).

## October 24: new published typed-capture bundle now allowed by guarded one-use transport — HOST ONLY

- **Reuse-first delivery improvement:** `scripts/serve_guest_native_scout.py` now supports explicit `--bundle typed-inline`, with a distinct exact URL and the SHA-pinned 74,254,755-byte single-file executable, while the existing `scout` default, one-use, exact-peer, expiry and no arbitrary-file serving remain. Both original and new ~74 MB sources passed **real full-file SHA preflights without opening a socket**.
- **Gates:** 14/14 focused new/legacy transfer tests, 26/26 combined sender/receiver tests and **549/549 full Python tests** passed. A preexisting Windows socket-abort flake in header-refusal receiver tests was fixed **in test harness only**, retaining exact refusal-code checks; production receiver unchanged. No guest transfer, V14 STOP or guest capture. [Transport proof and next gate](validation/typed-inline-bundle-transfer-host-2026-10-24.md).

## October 24: V14 live preflight; V15 PREPARED ONLY, foreground not confirmed

- **Read-only host observation at 19:30:35 UTC:** RIFT-Lab-1's V14 supervisor was ready/connected, disarmed and held the exclusive console; exact RIFT PID 6940/start ticks 639284177321390013/SHA and VMware PID 38044/log epoch unchanged. Canonical queue generation 1248, 0 pending, unblocked. **Guest `foreground=false`**, so a future UI operation must not assume focus. **No gameplay input.**
- **19:31:32 UTC:** normal same-epoch **V15 successor plan generated but not executed**. V14 remains owner; STOP not requested; no VM maintenance, bundle transfer or guest capture. [Observed evidence and guarded next steps](validation/typed-inline-capture-v15-preflight-2026-10-24.md).

## October 24: same-scan typed CLI HOST VALIDATED; tested guest bundle ready, not deployed

- **V2 implementation:** New `scout-copy-typed-native --request PATH --output NEW_DIRECTORY` uses an exact PID/start/executable-SHA-bound, **512 MiB/30 s/128-prefix** maximum private-memory scout and **at most eight** in-callback `RRAPIVAL2|{`-plausible **7 × 4 KiB** snapshots. Outputs are source-request/SHA-linked strict `native-memory-snapshot/1` originals with per-candidate status in `native-typed-inline-capture/1` `index.json`, published under a new folder by no-overwrite final directory rename. Post-capture process identity drift invalidates the manifest and suppresses usable snapshot files. The old prefix scout, V1 and gameplay controls are unchanged. [New command contract](reference/typed-inline-capture.md).
- **Real host validation:** The command actually scanned/copied the **Windows test process**, saved two-level content hashes, passed strict snapshot loader, and refused output overwrite/stale target. The **published single-file executable itself** also scanned/copied **28,672 test-process bytes** byte-for-byte and passed a separate published native `MZ` read/replay/stale-epoch smoke. Bundle: ignored `artifacts/validation/rr2-scout-copy-publish-oct24-01/RiftReader2.Live.exe`, **74,254,755 bytes**, SHA-256 **`484FC6A0980BCAC823154229B974B0BD18412A9053903A542BC0313EB5EF1716`**. Published trial manifest SHA **`E70078F55DE1780216E8C4AC7E7E0C4FB1E59724C5ABE1556E4AF5270D850DDF`**.
- **Gates:** full .NET **432/432** (139 Live + 293 core), Python **545/545**, Lua 5.1 **108** and actual Lua→C# **22** cases, targeted format, bundle publish and native self-process smokes passed. Stock all-in-one PowerShell validation **not completed** because PowerShell 7 is unavailable and PS5.1 changes native quoting/BOM; component checks were rerun independently. [Full real host proof and restrictions](validation/typed-inline-capture-cli-host-2026-10-24.md).
- **Live next step, NOT YET PERFORMED:** fresh exact V14/game/VM preflight and safe V14→V15 normal handover, SHA-pinned bundle transfer to guest, two distinct bounded read-only scan-copy acquisitions and original report transfers, strict wire advancement check, independently restored supervisor. Do not enter the V14-owned VM console concurrently. **Current fresh valid typed Lua frames, native XYZ agreement and game-patch resilience remain unproven.**

## October 24: complete pure scout→copy pass; 430/430 .NET tests

- **Integrated host-only discovery primitive:** Added `TypedApiInlineCapturePass.Run` to compose the 64 KiB prefix scanner, immediate plausibility recheck and SHA-bound seven-page copier **in the same callback before the next scan read**. A hard **8-candidate copy cap** and the original scan byte/time/match budgets prevent runaway work. It retains candidate-level false-prefix, moved-header, out-of-range, copy-limited and partial-time statuses, without promoting prefixes or incomplete scan coverage to typed frames. **No public guest CLI or report publication yet**, no game/VM access.
- **Actual verification:** Six new pure orchestration cases, plus the earlier real Windows self-process scanner→copy byte-exact smoke. **Full .NET 430/430 tests passed** (137 Live + 293 core); `dotnet format --verify-no-changes` for the changed source/tests passed. The next engineering gate is a strict exact-target CLI with no-overwrite, hash-linked `native-memory-snapshot/1` files and fail-closed process revalidation. [Pass evidence](validation/typed-inline-capture-pass-host-validation-2026-10-24.md).

## October 24: tested immediate prefix→memory-copy primitive — host only

- **Substantial V2 code milestone, no guest deployment:** New `TypedApiImmediateNeighborhood.Capture` is a bounded synchronous consumer for the previously committed `onMatch` hook. It rechecks exact `RRAPIVAL2|{` in the same process handle, rejects NUL/binary/stale markers without dumping memory, then retains **7 × 4 KiB pages / 28,672 actual bytes** centered on a plausible candidate, with per-chunk SHA-256, partial/unavailable failures, strict time gate and safe `native-memory-snapshot/1` wrapping. This avoids assuming the earlier hour-stale addresses are still valid.
- **Actual Windows host proof:** Added **11 focused tests**, including a real Windows self-process allocation: the true 64 KiB read-only native scanner called the inline hook, which used the true Windows 4 KiB memory reader to copy 28 KiB from the **test process**, byte-for-byte verified with process identity revalidation. Full .NET **424/424 tests pass** (131 Live + 293 core), targeted `dotnet format --verify-no-changes` and `git diff --check` pass. This is not proof of a RIFT typed Lua frame or a new guest command. [Detailed host validation and next gates](validation/typed-inline-neighborhood-host-proof-2026-10-24.md).
- **Next:** wire the collector into a bounded, versioned no-overwrite live CLI with exact target/request proof, capture limits and process invalidation handling; obtain independent samples using newly found positions. **V14 remains exclusive console owner; no new VM action.**

## October 24: immediate post-match capture hook — host-only implementation

- **V2 pure scanner improvement, NOT YET A LIVE FEATURE:** `TypedApiPrefixScout.Scan` now accepts an optional, synchronous `onMatch` observer notified of **retained matches in the current 64 KiB scan block before the next read**. The observer cannot receive cross-hole matches or candidate-overflow entries; existing `scout-typed-native` CLI and scan request/report remain unchanged and do not install an observer. This provides a tested seam for future **same-operation read-only neighborhood capture**, avoiding the roughly hour-long stale-address lag of the first live scout/snapshot follow-up. New focused tests cover prompt notification, overflow and split/hole cases. **No guest bundle deployed, VM console input or game read issued as part of this code change.**
- **Next:** add a bounded, provenance-rich immediate capture consumer and test it without the game before touching V14; there is no current qualified typed wire or XYZ. [Scanner contract](reference/typed-prefix-scout.md).

## October 24: TWO REAL read-only native snapshot reports recovered; V14 healthy

- **Live acquisition complete (17:44–17:45 UTC):** After a normal V13 STOP, exclusive VM console acquired two independent `snapshot-native` reports from the unchanged RIFT PID **6940** / start ticks **639284177321390013**, using the 3 × 28,672-byte exact-session source windows. Every one of **21 chunks per report** was complete and independently SHA-verified, with no holes. Sample A: **126,199 bytes**, SHA `32FE40D65E0F2312378797A50F69E005D754F50693C613777B7F9268841DFA33`; sample B: **128,139 bytes**, SHA `13AF9B26B9DD8A846029AA81BD6589D5A2BCC981F2BD033D418AF14DF35602C2`. Both full originals, transfer receipts and hashes are retained under ignored `artifacts/update-recovery-20261023-01/`.
- **Strict wire inspection is NEGATIVE in covered scope:** `inspect-typed-wire` published a separately hash-verified report with `status=unavailable`, `reason=before:no-complete-usable-frame-in-covered-scope`; both inputs cover **86,016 bytes**, but contain **zero complete candidate frames**. One scout marker at `0xD3DB230` persisted next to binary, not JSON; the other two addresses lost their marker as their heaps changed. **No typed-frame advancement, native XYZ comparison, or whole-process negative claim.** Immediate scan-to-copy is the evidence-driven next approach.
- **V14 safely restored (independent verification 17:52:10 UTC):** Exactly pinned V13→V14 handover closed the PowerShell console and started independent `pythonw.exe` V14 **PID 36776**, session **2**, `inJob=false`. Authenticated **ready/connected**, supervisor **running/cleanup verified**, unchanged RIFT foreground, guest **disarmed/idle**, canonical SQLite **unblocked/no holder/zero pending**, generation **1152**. **V14 now holds the VM console; no concurrent VNC or game input.** See [full real pair, hashes, decoder and recovery evidence](validation/typed-snapshot-first-live-pair-2026-10-24.md). The prep sections below are historical, not current owners or pending gates.

## October 24: V14 exact-epoch successor prepared; V13 still in command

- **Independent live read-only preflight (17:17:53 UTC):** V13 `pythonw.exe` PID **65364** remains authenticated ready/connected with supervisor and exclusive console healthy, guest disarmed/idle, RIFT foreground PID **6940**/start **639284177321390013**/unchanged executable SHA, VMX PID **38044**/exact same start/log epoch. Canonical SQLite queue: **unblocked, no holder or pending, generation 1128**. The guarded same-epoch handover helper then returned `handover-prepared-not-executed` for **V13→V14**; V14 plan/launcher saved no-overwrite. **No STOP or guest activity was issued**.
- **Guest snapshot transport prepared, not used:** The one-use guest stepper validates pinned 84 KiB request, V13 normal STOP evidence, quarantined queue, VM mutex, and foreground PowerShell screenshot before typing. Offline preview reported **24 bounded commands** and the reference screenshot classifier correctly distinguished PowerShell from RIFT. New guest-IP-restricted two-digest receiver (SHA/size declarations only, no memory content) passed **8/8 focused and 545/545 full Python tests**; report originals must still transfer via the existing one-use content-hash receiver. [V14 preflight and pending gates](validation/typed-snapshot-v14-preflight-2026-10-24.md).

## October 24: exact-epoch two-snapshot plan generated offline; live capture pending

- **Host-only follow-up complete (17:10 UTC):** The tested `scripts/plan_typed_scout_snapshots.py` consumed the original **2,902-byte**, SHA-pinned game scout report and created two **identical, no-overwrite `snapshot-native` request files** plus provenance manifest at `artifacts/update-recovery-20261023-01/rr2-typed-snapshot-plan-oct24-01/`. Each future sample selects **3 × 28,672-byte** windows, starting at **`0xD3D9000`, `0xD6BE000`, `0xD761000`**; total **86,016 bytes / 21 chunks**, 10-second limit. Request SHA-256 **`0BF11FCFB280BF4042DC97CA68DE98AA8099B4194F9DD2D241F34C82E7DFF92F`**; independent manifest hash **`C8D508350162FBF5D245F65BBE5E140DD6A5A8BECD3DF67E3810CC2ADDDDE3A7`**. **13/13 focused, 537/537 full Python, and 410/410 unchanged .NET 10 regression tests pass**; this is **not** evidence of actual guest snapshots or advancing Lua data. [Exact plan and gates](validation/typed-scout-snapshot-followup-plan-2026-10-24.md).
- **Pending guest acceptance:** Fresh exact-VM, game process and coordinator status required before using absolute addresses; V13 remains the exclusive owner until a genuine normal V13→V14 handover. Acquire two independent guest `snapshot-native` reports, transfer originals with SHA checks, restore healthy coordination, and run strict `inspect-typed-wire`. No game movement, memory writes, new VNC owner, or guest operation occurred while constructing this offline plan.

## October 24: FIRST LIVE typed-prefix scout; V13 restored and healthy

- **Real guest execution and recovered evidence (16:42–16:54 UTC):** The SHA-pinned 74,209,699-byte `scout-typed-native` executable ran read-only in RIFT-Lab-1 against unchanged RIFT PID **6940** / start ticks **639284177321390013** / executable SHA **`7C356C9DDE9E12FCBFF3C08D953B0630B48B1510A0FFB36E4EC164606E7B17BD`**. CLI exit **3** is its documented `partial` / `byte-budget-exceeded` status. Exactly **536,870,912 attempted and examined bytes**, one covered private span and **zero holes** yielded three `RRAPIVAL2|` prefix addresses: **`0xD3DB230`, `0xD6C0550`, `0xD763500`**. The scan covers **5.669%** of eligible private virtual bytes; recorded but untested continuation cursor **`0x7FFDFFF7`**. They are **candidate byte prefixes only**, not complete fresh Lua frames or XYZ.
- **Original report preserved and SHA independently checked:** `artifacts/update-recovery-20261023-01/rr2-scout-oct24-01-host.json` is **2,902 bytes**, SHA-256 **`87A67D74E2EC8E54530944B4C24893F605719D437F74A3F03FD81D367B9771F6`**, matching the guest and one-use transfer receipt; temporary transfer endpoints shut down. Detailed process, transfer, original screenshot hashes and operational receipts: [first live scout validation](validation/typed-prefix-scout-live-2026-10-24.md).
- **V13 normal recovery checked (16:54 UTC):** The previous V12 owner exited via STOP; only then did the exclusive maintenance scan run. Authenticated independent V13 `pythonw.exe` **PID 65364**, Windows session 2, now owns native console: **connected/ready**, supervisor **running**, initial cleanup verified, guest disarmed/idle, RIFT foreground, SQLite **unblocked, no holder or pending requests**, VM and game epoch unchanged. **Do not interact with its VM/VNC while it owns the console.** Next: design narrow, identity-bound `snapshot-native` windows for the three prefix hits; two time-separated snapshots and strict `inspect-typed-wire` require a new guarded V13→V14 handover.

## October 24: pinned native-scout transfer preflight and V13 plan (historical; now completed)

- **Reuse-first host→guest transfer ready, not launched:** New `scripts/serve_guest_native_scout.py` streams the exact **74,209,699-byte** hash-pinned V2 executable in 64 KiB blocks to only the existing VMnet8 guest IP and one route; it expires after one verified transfer or 600 seconds. Wrong peer, method, path, truncated content, and hash drift cannot count as success. **10/10 focused tests, 524/524 full Python suite passed**; actual Windows source-hash/size preflight passed without opening a listener. See [host-only transfer readiness](validation/typed-prefix-scout-transfer-2026-10-24.md).
- **V13 continuity prepared, not executed:** The existing same-epoch handover procedure pinned VMX PID **38044** and its unchanged log epoch, confirmed free canonical authority and V12 PID **15336** alive, and produced ignored V13 plan/launcher. V12 remains the live exclusive console owner; **no shutdown marker, guest input or transfer listener was issued**. Guest download, bounded scout, report return and normal V13 restoration are the next controlled acceptance gates.

## October 24: bounded typed-prefix scout CLI host-validated; guest trial pending

- **V2 implementation committed:** `c6908c8` adds the read-only, 64 KiB streaming `RRAPIVAL2|` scanner with coverage, holes, byte/time/match limits and overlap-safe resume cursor; `2e73b9a` adds `scout-typed-native`, exact process-epoch request validation, versioned hash-bound no-overwrite reports, and identity-invalidated status. Existing 4 KiB `snapshot-native` contract and V1 source were preserved.
- **Host-only validation:** 23/23 focused scanner/matcher, 4/4 focused CLI, **410/410 .NET 10** full solution (117 Live + 293 core), **514/514 Python**, **108 Lua + 22 real Lua-to-C# shared cases**, full .NET formatting and zero-warning Release build passed. The published single-file executable passed its own-process native identity/no-overwrite smoke; size **74,209,699**, SHA-256 `C34D1C9BC5EC134D50AE38FBE6A16D13B0DBAC9EC412D9C4F4714E3DDFD9876C` (ignored `artifacts/validation/rr2-scout-publish-20261024-01/`). **The one-shot PowerShell 7 composite was unavailable**, but its principal component gates ran separately. No RIFT guest memory was scanned. See [command contract](reference/typed-prefix-scout.md) and [host validation](validation/typed-prefix-scout-host-validation-2026-10-24.md).
- **Live state untouched:** most recent read-only coordinator status at **11:29 EDT** remained authenticated connected/ready, RIFT PID **6940** foreground, supervisor running, guest disarmed/idle. **No new guest binary, current Lua candidate, complete advancing typed frame, or native/Lua XYZ match yet.** Next: hash-pin the tested guest binary and execute the first bounded pass only after fresh exact-epoch/queue preflight and legitimate exclusive console release.

## October 24: handoff checkpoint — typed-prefix matcher committed, V12 live

- **New verified implementation (10:47 EDT):** `6db17e1` adds V2 `TypedApiPrefixMatcher` plus 12 passing focused tests. Full .NET 10 solution gate **395/395** (293 core, 102 Live); earlier Python **514/514** remains the last Python full-suite check. This pure code was **not deployed to the guest**. It reports `RRAPIVAL2|` prefix candidates only and does not verify a complete Lua frame.
- **Latest non-mutating live check (10:49 EDT):** V12 is authenticated **connected/ready**, owned supervisor **running** with initial cleanup verified; guest PID **6940** remains foreground, disarmed/idle, no sampled desktop input down. SQLite snapshot: authority **blocked=0**, holder absent, zero pending, fresh cleanup receipt `nav-cleanup:dd28b9be952b422e77ccf17cc7429a15e880545899ac9070163f4d3f083ccad9`. No VM or guest operation was performed in this check.
- **Resume from the handoff:** [October 24 operational handoff](handoff-2026-10-24-typed-prefix-scout.md) records current identity, last ten implementation/evidence commits, exact artifact checksums, tests, safe preflight and next acceptance gates. **Next**: connect the matcher to an explicitly bounded, exact-epoch 64 KiB V2 scanner and versioned report/CLI. No current typed Lua candidate, advancement or native/Lua XYZ qualification has been established.

## October 24: complete guest map on host; native coordinator V12 active

- **Lossless current-epoch report retained (10:21 EDT):** The full **2,831,071-byte** guest `native-memory-map/1` JSON is now at `artifacts/update-recovery-20261023-01/rr2-map-oct24-01-host.json` on the Windows host. Original guest, pre-upload, streaming receiver and independent host SHA-256 all equal `5A5F74EB80F81FBE86F7D04E9F2CCEA35D09709E18CDE959F2321DF9F04D9B3B`. The temporary one-use host-only upload receiver accepted exactly one hash-pinned POST and exited; no listener on 8765 remains. The new scoped receiver passed **12 focused** tests and the **514/514 full Python** suite; implementation checkpoint `183bd71`.
- **Map anatomy verified from actual JSON:** **20,838** committed/readable non-guard regions, totaling **7,846,682,624 readable virtual bytes** (not RAM usage); **19,956** private regions hold **7,648,837,632** bytes. Historical October 16 typed-frame absolute addresses are **not mapped as readable** in today's RIFT PID **6940**, confirming those old absolute locators cannot be reused. No current typed Lua frame or native/Lua XYZ agreement is claimed.
- **Coordinator restored safely (10:23 EDT):** After genuine V11 STOP/release, the exact source/VM-pinned V12 launched independently as `pythonw.exe` PID **15336** (Windows session 2, not in Workbridge's job). Authenticated status: guest connected/idle/disarmed and RIFT foreground, coordination ready, owned supervisor running with `initialCleanupVerified=true`. Read-only SQLite: **blocked=0**, holder absent, zero pending, new cleanup receipt; **no manual queue reset**. The earlier V11 checkpoint below is historical.
- **Next meaningful gate, revised after reuse-first code review:** One 64 MiB snapshot covers less than 0.9% of the private readable space, so build a **bounded V2 marker-only scout** for `RRAPIVAL2|`, reusing the existing 64 KiB streaming scanner and exact-epoch guards. Use positive prefix addresses to select small `snapshot-native` ranges for two advancing `inspect-typed-wire` samples, then compare native XYZ. See [scout design](research/typed-prefix-scout-reuse-2026-10-24.md) and [full-map transfer/V12 evidence](validation/guest-map-report-transfer-2026-10-24.md).

## October 24: current-epoch guest map succeeded; native coordinator V11 restored

- **Read-only guest acquisition succeeded (09:53 EDT):** Under exclusive VNC maintenance after a genuine V10 STOP/release, guest `RiftReader2.Live.exe map-native` returned `MAP_EXIT=0`, `MAP_STATUS=complete`, and **20,838** regions for exact RIFT PID **6940**, start ticks **639284177321390013**, unchanged executable SHA-256. The 276-byte request's guest SHA matched `F1C41A5F...`; guest report SHA-256 is `5A5F74EB80F81FBE86F7D04E9F2CCEA35D09709E18CDE959F2321DF9F04D9B3B`. The full JSON remains **guest-local**, not yet transferred to host; screenshots and one-use receipts are preserved under ignored artifacts. No Lua frame, native XYZ match, game movement or memory write was claimed.
- **Verified safe restoration (09:58 EDT):** Guest PowerShell was closed and Rift foreground verified. Independent V11 `pythonw.exe` PID **60420**, Windows session **2**, outside the Workbridge job, started from the exact VM/config/runtime-hash-pinned plan. Authenticated status: connected, coordination ready, owned supervisor running with `initialCleanupVerified=true`, guest idle/disarmed and foreground. Its normal startup reconciliation returned the canonical SQLite queue to **blocked=0**, no holder, zero pending, with new cleanup receipt. **No manual queue reset.** Earlier V10/V11 preparation statements below are historical snapshots, superseded by this V11 live state.
- **Superseded after the 10:23 EDT transfer:** The complete report was subsequently copied and hash-verified on the host, and V12 now owns the live coordinator. The still-open work is bounded snapshots, typed-wire advancement and same-epoch native/Lua XYZ agreement; see the newer section above and [the original guest map evidence](validation/current-epoch-native-map-2026-10-24.md).

## October 24: typed Lua wire — offline inspector verified; live acquisition pending

- **V2 bounded analyzer now exists:** Added `inspect-typed-wire` for two existing `native-memory-snapshot/1` files. It reuses the strict hash-verified snapshot loader, never bridges unavailable chunks, searches complete `RRAPIVAL2|` v0.6.0 strings, rejects malformed/incomplete/conflicting copies, and requires same game process, source player, advancing sequence and `Inspect.Time.Frame`. It reports XYZ as `advanced-in-covered-scope` only, not globally unique/fresh or native-field qualified. This does not interact with VMware or V1.
- **Validation:** 19/19 focused .NET tests, **383/383 full .NET 10** (293 core + 90 Live), clean scoped `dotnet format --verify-no-changes`, and CLI help smoke. The prior full Python suite was **502/502**; the PowerShell 7 composite runner remains unavailable through Workbridge. See [offline typed-wire validation](validation/typed-wire-offline-inspector-2026-10-24.md) and [usage contract](reference/typed-wire-snapshot.md).
- **Status after the subsequent live map milestone:** This offline checkpoint's `map-native` blocker is now resolved for current RIFT PID 6940; two bounded `snapshot-native` reports, host retention of the full map, fresh typed frames, and Lua/native XYZ agreement are still pending. See the newer section above.

## October 24: verified three-frame visual baseline

- **Three distinct foreground RIFT frames (12:21Z / 12:52Z / 12:53Z):** Existing V10 PID **8168** acquired two more authenticated Track B screenshots with unique queue leases; all requests **succeeded** with independent STOP/release cleanup and no ARM, movement, game keys or manual queue reset. Each verified BMP is **1211×686**/32-bit, 3,323,038 bytes, tied to unchanged RIFT PID **6940**/start/build and VMware PID **38044**. Host capture IDs, instants and hashes are distinct.
- **Temporal QA, not motion qualification:** Deterministic pixel comparisons show **73.5576%** changed in frame 01→02 (~31 min), **39.2586%** in 02→03 (~87s), and **42.1977%** within the central-world ROI in the latter pair (mean RGB delta 0.5093). Scene animation/UI noise remain possible; these numbers do not prove player/camera motion or object recognition. Added reusable offline `scripts/compare_native_frames.py` with **6/6 tests** and no-overwrite reports under ignored artifacts. Both this suite and handover tests are included in `scripts/validate.ps1`. See [three-frame evidence](validation/native-v10-temporal-frames-2026-10-24.md).

## October 24: typed Lua readback blocker — targeted repair research

- **Source-level cause confirmed, live fix still pending:** The V1 observer’s default 4 GiB/10 s broad private-memory scan stops with `scan-byte-budget-exceeded`; its incomplete pass deliberately prevents typed freshness evaluation. No evidence shows a missing Lua frame or changed game binary. The last blocked observation belonged to the older October 23 game epoch, **not yet remeasured** for current PID 6940.
- **Positive reuse evidence found:** An actual October 16 two-sample typed addon capture (same executable SHA-256) reported advancing source sequences **5603→5608** and frame clocks **5302.787→5305.596**, with **5→3** candidate copies. The selected heap address changed within the same process; old absolute locations are invalid for today’s process. Source/parser/producer hashes, exact frame contract and a bounded-scanning acceptance design are captured in [typed API recovery research](research/typed-api-bounded-recovery-2026-10-24.md).
- **Next core milestone:** obtain an exact-current-process bounded map/snapshot in the guest, locate complete typed wire frame(s) without budget expansion, require independent source advancement, and compare same-epoch Lua XYZ with native root RVA `0x32E0200`. No V1 edits, VM settings changes, additional network port or gameplay input were made by this research.

## October 24: guarded same-VM-epoch coordinator preparation

- **Prepared but did not launch V11 (12:33Z):** Added explicit `--same-epoch` to `scripts/prepare_native_host_handover.py`. It demands the exact unchanged VMware identity, a live V10 owner, matching config/runtime hashes, and read-only SQLite proof of `blocked=0`, no holder/pending requests, and a cleanup receipt. The existing restarted-VM mode still requires queue quarantine and a changed VM epoch. Python-only plan creation prevents JavaScript rounding of Windows 64-bit `startTicks`.
- **Verified live without interrupting V10:** V11 plan and launcher exist under ignored `artifacts/update-recovery-20261023-01/`; the V11 plan preserves exact `startTicks=134372941117887852`, all five runtime hashes, full VM identity, and has no shutdown marker. V10 PID **8168** remains alive; queue free/unheld/cleaned, no actions dispatched. **V11 is not running** and is valid only while this VM process epoch remains unchanged.
- **Tests:** 7 focused handover, **496 Python**, **364 .NET** passed, plus `git diff --check`. The full `validate.ps1` runner was not completed: PowerShell 7 executable unavailable via Workbridge; Windows PowerShell 5.1 fallback mispassed Lua inline-code quotes on its first test. See [same-epoch handover evidence](validation/same-epoch-native-host-handover-2026-10-24.md). Next: resume field qualification using the verified V10 capture; no coordinator handover is needed for read-only discovery.

## October 24: receiver and coordinated host restored after VM epoch change

- A fresh host read-only check at 2026-10-24T10:30:44Z confirmed vmware-vmx PID 38044 and its VNC listener on port 5905, with no native listeners on 49712/49715; old V7 coordinator PID 34352 no longer exists. V7 had first refused orderly shutdown (`shutdown-release-unverified`) and was terminated only after exact-process/no-in-flight checks. **This was not a guest STOP/release or cleanup receipt.** The prepared V8 coordinator has not been launched; its plan must be rechecked against the current VM epoch.
- The last documented read-only canonical SQLite snapshot for `vm:rift-lab-1` recorded **blocked=1**, holder absent, no cleanup receipt, and zero pending work. That queue was not queried in this follow-up process/port check. Preserve its database/journal/history; never infer that the emergency host exit unblocked it. RIFT pixels were visible through a separate host screenshot route, but authenticated guest-receiver readiness and unattended startup are still unverified.
- **Live native capture qualified (12:21Z):** V9's first leased capture was correctly rejected because RIFT was background; its request was cancelled and cleaned. After a clean supervisor-backed V9 shutdown, a taskbar click brought RIFT to the foreground without gameplay input. Losslessly generated V10 passed all identity/hash/queue checks, connected as independent PID **8168**, supervisor `initialCleanupVerified=true`. One authenticated leased screenshot succeeded: **1211×686 BMP, 3,323,038 bytes, SHA-256 `28297faf...`**, visually confirmed world/HUD with no window occlusion. Request `rr2-v10-scout-20261024-01` is **succeeded** and queue returned to free/unheld/zero-pending after verified STOP/release. No ARM/movement. V10 is current as of this checkpoint; guest reboot auto-start remains unproved. See [V10 live capture evidence](validation/native-v10-foreground-capture-2026-10-24.md).
- **Recovery completed (12:03Z):** The already installed current-user `RiftReader2 Receiver` Startup shortcut passed the pinned installer’s `already-installed`/exit-0 check. V8 first started without a connected guest, then **gracefully shut down** with no supervisor, verified exit and closed ports. The historical V9 host (PID **50980**, Windows session 2) was **connected/ready** to the correct guest and game PID 6940, supervisor `initialCleanupVerified=true`, guest disarmed/idle, no held keys. Read-only canonical SQLite inspection confirmed **blocked=0**, no holder, fresh cleanup receipt, zero pending work, with **no manual queue reset**. True unattended logon/reboot recovery remains untested. See [live recovery completion](validation/receiver-guest-recovery-2026-10-24.md).
- **Guest ZIP verified, manifest present, receiver not yet connected:** Fresh bounded VM-console interaction found an already downloaded ZIP in `C:\Users\mrkoo\Downloads` whose *guest-computed* SHA-256 exactly matched pinned `ab5242d0317257dc2b2328f0bc1da98cc24088a2140ea4d968a29c86c23f708f`. An additional one-shot HTTP transfer received the exact guest request, but Chrome blocked that newer download as insecure; no security override was made. The previously extracted six-file folder was visible. In guest Windows, `CHECK-STATUS.cmd` validated the installed manifest/launcher/receiver/config and returned **`state=start`, `connectionVerified=false`, exit 0**, meaning receiver launch is possible, **not** that it is running. Those were subsequently verified in the recovery-completion checkpoint above. See [live guest recovery checkpoint](validation/receiver-guest-recovery-2026-10-24.md).
- The intact and SHA-256-verified six-file v2 guest installer ZIP has been placed into a new one-click Windows IMAPI2 ISO (63,488 bytes; SHA-256 507002784F251628E05DA12AEAD4F70391C6F88CFC3D6D3180D8A1C5174F25A1). Independent Joliet extraction confirmed the embedded ZIP byte-for-byte; 4/4 focused tests passed. **This is host media only:** the VM optical image remains unchanged, no guest installer ran, and no guest input was sent.
- **Next after restoration:** continue read-only RIFT field-discovery work through the authenticated, leased native host; review current pixels and keybinding evidence before any new bounded game input. Separately qualify one controlled guest logoff/logon and later VM reboot for **unattended** receiver Startup, preserving the canonical queue and requiring fresh cleanup/identity verification each time. The earlier [ISO/transfer preparation](validation/receiver-iso-host-prep-2026-10-24.md) remains historical host-only evidence, not a needed transfer step now.

## Receiver transfer — existing Pythonw firewall exception reused

**A limited-duration native Windows transfer endpoint was deployed on the host,
not inside guest Windows.** The existing Python 3.14 `pythonw.exe` had an enabled
Windows Firewall inbound TCP Allow rule (Public profile), unlike `python.exe`.
Using Python's standard HTTP server with a thin single-file/IP restriction, a
normal session-1 Pythonw process was launched independently of Workbridge and
verified still listening after the Workbridge job exited.

Observed launch: **2026-10-22T09:39:42.901691Z / 5:39:42 a.m. EDT**, PID 39644,
bind `192.168.56.1:8765`, allowed guest source `192.168.56.128`,
one pinned ZIP, and automatic stop after one download or ten minutes. **Do not
treat the historical PID or listener as permanently current.** Last checked
2026-10-22T09:42:04Z: running, zero downloads, guest installation unverified.
The existing native coordinator remained connected/ready, RIFT was not foreground.

Seven isolated HTTP tests passed, including an actual Pythonw.exe process,
exact file/host limits, HTTP 403/404/501 refusal, checksum, and automatic exit.
The real PowerShell launcher preflight passed; a simultaneous second launch was
correctly refused because port 8765 was already owned. No Windows Firewall,
VMware isolation, administrator rights, game input or guest credentials changed.
A valid package was also copied non-destructively to the existing configured
host media folder `C:\RIFT MODDING\Media\RR2-Guest-Startup-v2-20261022.zip`,
but guest HGFS remains explicitly disabled and guest read access is NOT proved.

If the live listener has expired, the physical-host launcher is
`artifacts/receiver-milestones-20261022-01/START-RECEIVER-TRANSFER-PYTHONW.cmd`.
In signed-in guest Windows, open
`http://192.168.56.1:8765/RR2-Guest-Startup-v2.zip`, verify ZIP SHA-256,
extract, and run `INSTALL-ONCE.cmd`. Host
`CHECK-RECEIVER-TRANSFER.cmd` reports a transfer receipt. No guest download
or startup installation has been established; GuestInfo remained empty.
Next acceptance still requires the one-time guest installation, then a
receiver restart and separate Windows guest login/reboot qualification.
See [the transfer investigation](validation/receiver-transfer-pythonw-2026-10-22.md).
Artifacts: `artifacts/receiver-milestones-20261022-01/`.

## Historical three receiver deployment milestones — host-side work complete

**Scope: host delivery and verification; the guest Startup shortcut is NOT yet installed.**
M1: standard-library Python HTTP transfer bound to private VMware **VMnet8 NAT-side**
address `192.168.56.1` was proven locally, with a
SHA-256-matching download and no VMware isolation/firewall changes. The server
was shut down; no guest-initiated download was claimed.

M2: six-file **v2** guest package adds launcher SHA-256 verification before
installation, status, or removal. Thirteen real Windows CMD/disposable checks
passed, including tamper, missing file and wrong-machine rejection. New ZIP:
`artifacts/receiver-milestones-20261022-01/host-only-download/RR2-Guest-Startup-v2.zip`
SHA-256 `ab5242d0317257dc2b2328f0bc1da98cc24088a2140ea4d968a29c86c23f708f`.
Recommended host launcher: `artifacts/receiver-milestones-20261022-01/START-HOST-ONLY-TRANSFER-v2.cmd`.
The old v1 package and launch script are retained only as prior evidence.

M3: `scripts/verify_guest_recovery.py` provides read-only, exact-VM/host/
receiver/game and durable-queue baseline-and-compare checks. **18 focused tests
passed**. The live baseline succeeded while RIFT was **not foreground**;
an immediate no-restart comparison was correctly refused. A positive future
comparison by itself does NOT establish an actual Windows reboot or unattended
shortcut launch. Full main-repository gate: **364 C# / 462 Python**, 108 Lua and
22 shared Lua/C# checks, zero-warning Release. Totals overlap the focused tests.

The current coordinated native host and canonical authority were left running.
No guest install, receiver restart, VM reboot or movement trial was attempted.
Guest-side package transfer, a one-time normal-user installation and the actual
logon/restart trial remain required. Do not claim autonomous reboot recovery yet.
Read [the three-milestone evidence](validation/receiver-deployment-reuse-first-2026-10-22.md).
Ignored artifact root: `artifacts/receiver-milestones-20261022-01/`.
Previous dirty work/Git history and private config were preserved; no commit/push.

## Historical receiver deployment — original Windows Startup package

**Guest installation still pending.** Reuse-first verification selected Windows'
current-user Startup folder and the already tested RiftReader2 PowerShell launcher
rather than building another service, credential store, execution channel, or
privileged scheduled task. Microsoft documents the Startup folder; VMware's
supported guest-execution commands require separate guest Windows credentials.

Host-side package:
`artifacts/receiver-reuse-20261022-01/RR2-Guest-Startup.zip`
(SHA-256 `b219c79b52e70bf2fbbcfa06f0e0d3793174bf9a0f9f1b40c19a49a37f547712`).
It includes the unchanged launcher, an interactive one-time installer, status
checker, removal shortcut and instructions. Five packaged entries were verified,
and the existing launcher tests passed 3/3 (including its disposable 38-check
PowerShell contract). No guest binary, configuration or credential is included.

Read-only detection first confirmed the exact VM (PID 52872), then a connected
and ready native host; RIFT PID 5076 was disarmed but **not foreground**.
Guest management endpoints WinRM 5985/5986, SMB 445, and RDP 3389 were not
listening. The coordinated console mutex remained held; it was not bypassed.
No VM input, host restart or source/runtime modification occurred.

**Next:** a single installation while logged in to guest Windows: transfer
the package with an existing authorized VMware/USB file-copy method, extract it,
run `INSTALL-ONCE.cmd`, verify `shell:startup` and `CHECK-STATUS.cmd`.
Only after the actual shortcut works should the guest logon/restart test be
declared complete. Until then, autonomous reboot recovery remains **unproved**.
See `artifacts/receiver-reuse-20261022-01/PLAN.md`. Do not rerun the
previous blocked guest-console diagnostics or old single-use maintenance helpers.

## Historical receiver restart recovery — tested launcher; guest installation blocked

**The restart problem is still open. No guest Startup entry was installed.**
The current-user receiver launcher and installer/removal tests are integrated,
not deployed. The final isolated gate passed **364 C# / 444 Python** and existing
Lua contracts; three main focused cases passed, including 38 PowerShell contract
checks in temporary directories. These are not guest reboot/recovery evidence.

Two guest transfer attempts did not return the required acknowledgment and stopped
before installation. Each restored the coordinated host and original queue. A
separate Run-dialog diagnostic confirmed that shortcut visually but typed no
command text. A subsequent visible diagnostic was blocked by the tool safety
check and did not execute; it was not rerouted around the block.

At **2026-10-22T07:33:00.941243Z / 3:33 a.m. EDT**, the restored native host was
**PID 6560** (start ticks 134371277545443317), connected/ready with its watchdog
running. VMware 52872, RIFT 5076 and receiver 8b9468f7712941f487a232b6cf7c5329
retained their identities. Guest state: idle, disarmed, no recovery or sampled
held input. **RIFT was not foreground**; do not claim movement readiness.
The canonical queue had no active, queued or cleanup requests and kept its history.

Current process receipt and wrapper:
`artifacts/receiver-startup-20261022-01/evidence-a03/restored-host-process.json`
and `artifacts/receiver-startup-20261022-01/run_restored_host_a03.py`.
Current absent shutdown marker:
`artifacts/receiver-startup-20261022-01/STOP-NATIVE-HOST-A03`.
The prior host PID 54952 and shutdown markers below are historical. Re-detect the
actual host before maintenance; do not reuse old activation or reset the queue.
No VM, game or guest-receiver restart occurred in this task; three native-host
maintenance restarts used verified orderly shutdown, not forced termination.

Next: resolve the observable/permitted guest setup channel, install the tested
startup helper, prove receiver restoration via the actual shortcut, then qualify
one real guest logon/restart. Do not add more control-framework milestones instead.
See [the partial recovery report](validation/receiver-startup-recovery-2026-10-22.md).
Evidence: `artifacts/receiver-startup-20261022-01/`. Native runtime source, original
config, prior source work, Git index and HEAD were preserved; no commit or push.

## Historical NAV-SCHED-02I: coordinated host active and live-verified

**The production ownership system is now enabled on recovered RIFT-Lab-1.**
Native host PID 54952 replaced the older host after verified
STOP/idle release, without restarting VMware, RIFT or the guest receiver. The
original configuration/ports/credentials are unchanged. Fresh VM detection
preceded access. Activation: 2026-10-22T05:39:31.854007+00:00.

Actual host startup now owns one durable queue, the known console mutex, and a
verified supervisor for every guest connection. Reconnect joins the previous
supervisor and invalidates old grants/queued work using exact-row reconciliation
before fresh cleanup. Existing authority on process restart requires explicit
reconciliation; never delete/reset the queue to make a blocked state disappear.

Live no-movement acceptance passed: unleased capture refused, issued-lease capture
saved and hash-checked, request finished after verified cleanup, completed token
refused, known console contender excluded. After 135 seconds idle, **1
automatic reconnect(s)** returned the same host to ready, with no outstanding
requests. No ARM/action/movement was sent; cleanup STOP was sent and verified.
The capture was not visually reviewed, so it is not a fresh movement review gate.

Both final candidate and main gates passed **364 C# / 441 Python**, **108 Lua /
22 shared cases**, zero-warning Release, synthetic smoke and deterministic replay.
34 new Python cases are included. The failed fixture run and shutdown-journal
regression remain retained; diagnostics cannot unlock a blocked shutdown on write
failure. Code review was by the implementing assistant, not independent review.

Authority: `artifacts/native-coordination-live/queue.sqlite3`, resource
`vm:rift-lab-1`. Process receipt and launch/shutdown details are in
[the activation report](validation/navigation-coordinated-host-2026-10-22.md).
Evidence: `artifacts/navsched02i-20261022-01/evidence/`.
**Do not repeat the single-use activation or reuse old process IDs.** No OS
autostart/service was installed. Preserve queue/history and re-detect on resume.

Next: return to field-discovery/navigation experiments using the live ownership
system, with fresh screenshot/keybinding review before any bounded input. Known
cooperative console exclusion does not cover manual VMware UI or arbitrary bypass
clients. Git staging/HEAD, earlier source work and original config were preserved;
no commits, pushes, dependency or external-repository changes.

## Historical NAV-SCHED-02H: shared console exclusion qualified offline

The coordinated gateway can now reserve the existing per-VM Windows console
mutex for its lifetime, including idle periods and guest reconnects. Known V1/V2
console capture/bootstrap and legacy experiment entry points are blocked while
reserved. Native requests on other threads borrow that ownership but retain VM
identity, lease and supervisor checks. Native STOP/status/release remain usable.

Acquisition requires denied-first supervision and an exact configured VM. A
pending release keeps the lock until an explicit same-thread retry; another
thread cannot close the owned handle. Identity drift blocks native admission
without silently unlocking the console. Local lock release is not proof of guest
input cleanup, and production teardown must stop/join supervisors first.

The full isolated gate passed **364 C# / 407 Python**, **108 Lua checks / 22 shared
cases**, zero-warning Release, synthetic native smoke and deterministic replay.
There are **27 new reservation tests**; focused regression contains 286 cases.
The installed legacy mutex/observe tool and fake-adapter experiment entry paths
were verified against disposable VM paths with external sources unchanged.
Final promoted-checkout and preservation results are saved in
`artifacts/navsched02h-20261021-01/evidence/milestone-complete.json`.

**Not activated on the recovered host.** This adds an internal construction
option, not a new live config or automatic restart. The existing connection was
freshly identified before guest status; no live input, capture, ARM, STOP or
console reservation was sent. Prior source changes, config, Git index and HEAD
are preserved; no external-repository edits, commit or push.

Next: production per-session supervisor startup and explicit existing-resource /
reconnect reconciliation, then reviewed activation and one bounded live trial.
Known lock-participating legacy callers are excluded when ownership is enabled;
manual VMware UI and arbitrary bypass callers are not covered. See
[shared console evidence](validation/navigation-console-exclusion-2026-10-22.md).

## Historical NAV-SCHED-02G: native caller ownership and denied-first reconnects

HTTP, CLI and the browser panel now carry explicit ownership credentials to the
existing send-boundary queue check. Private lease files are bounded to 8 KiB;
only request ID/token are forwarded out-of-band, never to the guest or journal.
Older hosts reject the envelope and callers never silently retry without it.
STOP/release/status remain usable without a lease file. Panel import, replacement
and clearing invalidate prior reviews and prevent an accidental unleased fallback.
The panel no longer labels Q/E as guaranteed strafing bindings.

An explicit `require_supervisor=True` gateway construction option starts every
newly authenticated session suspended before publication. Reconnects cannot
inherit the former policy/lease. This is a composition option, not a new live
configuration switch; the recovered host remains unchanged and uncoordinated.

Focused tests passed **259** (22 new Python cases); the panel harness includes
eight additional ownership scenarios. The full gate passed **364 C# / 380 Python**,
**108 Lua checks / 22 shared cases**, zero-warning Release, native smoke,
formatting and deterministic replay. These counts overlap. Final hashes and
main-checkout acceptance are recorded under `artifacts/navsched02g-20261021-01/evidence/`.

The recovered VM was identified before guest status and was connected, foreground,
idle/disarmed and recovery-free. Re-detect rather than reuse those observations.
No live input, capture, ARM, STOP, host restart, new guest binary or configuration
change occurred. No staging, commit or push. Prior source changes remain preserved.

Next: reconcile VM-console/bootstrap/legacy ownership, wire per-session owned
supervision and explicit reconnect reconciliation into production startup, then
review activation and a bounded live trial. Manual callers can transport issued
grants; grant issuance/heartbeat/finish still belong to the coordinator. Full
live multi-controller exclusion is not claimed. See
[native caller verification](validation/navigation-native-callers-2026-10-21.md).

## Historical NAV-SCHED-02F: owned supervisor lifecycle complete offline

The recovered VM/control connection was freshly verified before guest status:
VM PID 52872, RIFT PID 11748, same receiver instance, foreground, idle/disarmed,
no recovery and no sampled held input. The live host is not restarted or
hot-reloaded by this source increment. Refresh identities and status on resume.

The new `OwnedSupervisor` explicitly owns startup, one joinable watchdog thread,
lease-expiry cleanup and shutdown. Readiness requires saved identity-bound cleanup
and the active runner; delayed start/stop never silently enables actions or claims
finished cleanup. Concurrent stop callers share one shutdown. Failed or stopped
supervision keeps the resource blocked and does not replay work or rebind targets.

A reproduced startup registration race is fixed: `require_absent=True` rejects an
existing resource inside the registration transaction. Session preparation also
excludes competing composition/cleanup without suspending an already running
owner. Six test processes produced exactly one new authority owner.

The expanded focused suite passed **237 tests** (25 new), and the isolated full
gate passed **364 C# / 358 Python**, **108 Lua checks / 22 shared cases**, zero-warning
Release, native synthetic smoke, formatting and deterministic replay. Focused and
repeated counts overlap. Final source hashes, full-gate and main regression results
are retained in `artifacts/navsched02f-20261021-01/evidence/`.

**Not live-enabled.** The ordinary native host still does not construct the
supervisor. Next: route manual panel/CLI and VM-console/legacy controllers through
one ownership contract, publish authenticated sessions only after deny-first
startup, then review activation. No movement, ARM, STOP, new guest binary,
configuration change, live queue creation, service restart, Git staging or commit.
See [owned lifecycle validation](validation/navigation-owned-supervisor-2026-10-21.md).

## Historical native connection recovery — October 21, 2026, evening

**The missing native host/receiver connection is restored and live-tested.**
Exact VMX/log/process-start/listener checks identified recovered RIFT-Lab-1
before any console access. The existing host was restored as a normal user
process that survives its bounded launcher; the existing hash-verified guest
receiver was started without a new binary or configuration change.

Observed identities for this recovery (refresh them on resume): VM PID **52872**,
host PID **49956**, RIFT PID **11748**, guest instance
`ad6bffc45e804a879a00d6f2a4c299df`, machine `DESKTOP-8632QPL`.
Native agent/UI ports **49712/49715** are restored. Fresh authenticated status
reports RIFT foreground, disarmed, idle, no recovery and no sampled held input.
Native screenshot capture and release-only STOP passed. A **135-second idle
reconnect test** recorded actual disconnect/reconnect journal events and returned
the same receiver/VM/game, still idle/disarmed, at **9:33 p.m. EDT**.

Windows bootstrap keyboard input was used to inspect/start the receiver and
restore game foreground. No native ARM or character-movement command was sent.
The first transient host launch and unsuccessful guest command launches are
retained as failed evidence, not successful deployments. No host/VM reboot,
credential, firewall, dependency, Git staging, commit or push was performed.
Implementation source and host configuration matched their baseline hashes.

**Do not repeat recovery merely because older sections say disconnected.**
First use fresh host/VM detection and native status. Normal host/guest processes
are running; no automatic Windows-startup service/task was installed. The
current bounded transport is now running in the restored host. NAV-SCHED
policy/watchdog/manual-path integration remains a separate unfinished rollout;
this restoration does not claim multi-worker exclusion or navigation success.

Report: [native connection recovery](validation/native-control-recovery-2026-10-21.md).
Evidence: `artifacts/native-recovery-20261021-01/evidence/`.
Before further live experiments, verify current game identity, foreground,
text-entry state and fresh visual evidence; do not reuse old review/arm tokens.

## Historical NAV-SCHED-02E: recovered VM verified; guarded bootstrap offline

Read-only detection at 9:01 p.m. EDT found exactly one VMware VM, matching
`C:\\rift modding\\VMs\\RIFT-Lab\\RIFT-Lab.vmx`, and VM process PID 52872
owning port 5905. The configured native control ports had no listener and the
status call returned WinError 10061. **VMware is running, but the RIFT guest
receiver and control host are not verified.** Do not send actions or use old
VM/guest process identities; detect everything again on reconnect.

`nav_supervisor_bootstrap.py` now prepares a new single-resource authority from
a qualified guest session and existing durable queue, initially **blocked**.
It suspends controls before read-only startup qualification, rejects reused
resource records, installs exact-resource admission, and constructs—but does not
start—the watchdog. Failures leave the session blocked. Six fake-guest integration
checks passed. The full repository gate passed **364 C# and 333 Python tests**,
108 Lua checks, 22 shared cases, and 291 relative documentation links; the
Release build had zero warnings. Closing host inspection still found only the
VM port 5905, without native control listeners. It is **not wired into the live host**; manual and legacy control
ownership, supervised runner startup and final release gates remain.

See [recovery and bootstrap report](validation/navigation-recovered-vm-bootstrap-2026-10-21.md).

## Historical NAV-SCHED-02D: startup identity preflight, offline

A new read-only `qualify_startup` helper collects two fresh status responses
from the same authenticated session and verifies durable VM/guest/RIFT identity,
idle/disarmed state, no recovery, and no sampled held inputs. It produces a
proposed resource epoch but **does not register an authority, install a policy,
start a watchdog, or enable gameplay control**. Changing command sequence
numbers are intentionally ignored; missing identity or unsafe state fails closed.

Eleven preflight checks, including real disposable guest framing, passed.
The final full gate passed **364 C# and 327 Python tests**, 108 Lua checks,
22 shared cases, zero-warning Release and 288 relative links. Evidence:
`artifacts/validation/20261021T225624Z-3ed013d8`.
The native endpoint refused the connection (WinError 10061), and read-only
host inspection found no VMware VMX process or matching control-port listener.
Current RIFT-Lab-1 connectivity is **not confirmed**. No restart, arming,
movement, or screenshot replacement was attempted.

Next: trusted startup authority/policy/watchdog composition, and manual/legacy
ownership reconciliation, before any reviewed activation. See the
[startup qualification report](validation/navigation-startup-preflight-2026-10-21.md).

## Historical NAV-SCHED-02C: stalled-send handling qualified offline

Authenticated-session frame writes now use nonblocking I/O with a two-second
whole-frame budget, a bounded send-lock wait, and a bounded-buffer reader.
Partial progress cannot extend the deadline. Failed/partial sends close the
session and fail pending requests without replay or a fabricated STOP/release.
The watchdog integration test confirms the resource stays blocked afterward.

Focused validation passed **195/195** (32 new transport cases). The isolated full
gate passed **364 C# tests, 316 Python tests, 108 Lua checks and 22 shared cases**,
zero-warning Release, locked restore, format, synthetic native smoke and replay.
Three additional runs passed all 96 executions of the same 32 transport tests;
these are repetitions, not extra unique tests. Full job:
`navsched02c-full-gate-20261021-01`. Main regression and preservation are recorded
in `artifacts/navsched02c-20261021-01/evidence/milestone-complete.json`.

**Not activated on the live host.** No game input, ARM, runtime restart, guest
installation, configuration change, Git staging, commit or push occurred.
Prior uncommitted work is preserved. See [transport validation](validation/navigation-bounded-transport-2026-10-21.md).
The two-second budget is for sending, not an end-to-end or hard real-time promise.

Next: fresh trusted startup identity/authority binding and policy/watchdog
lifecycle composition, then manual panel/CLI and competing VM-console/legacy
ownership participation. Activation and a bounded live trial still require fresh
visual review and independent observations. Do not repeat this completed slice.

## Historical NAV-SCHED-02B: expiry watchdog and verified cleanup, offline

The next integration slice adds a pinned-session LeaseWatchdog and a local
cleanup exclusion/drain boundary. Expiry now drives STOP in the fake-guest tests;
cleanup is published only after exact identity checks, successful STOP, drained
requests, fresh idle/disarmed/recovery-free status, no sampled held inputs and a
saved receipt. Uncertainty latches access blocked; an explicit cleanup retry does
not replay the original action. Shutdown stops but does not free the resource.

Focused validation passed **163 tests**, including **41 new cases**. The isolated
full gate passed **364 C# tests, 284 Python tests, 108 Lua checks and 22 shared
Lua/C# cases**, zero-warning Release, locked restore, format, native synthetic
smoke and deterministic replay. Full job: navsched02b-full-gate-20261021-01.
The first focused run exposed delayed waiter settlement on disconnect; close now
fails pending local waiters directly. The failure and diagnostic remain retained.

**Still not live-enabled.** Construction starts no process/thread; the explicit
watchdog loop ran only in disposable tests. The running RIFT-Lab-1 host, guest and
configuration were not restarted or armed, and no game input or screenshot
replacement was sent. The nine prior NAV-SCHED-02A source changes were preserved.

Next: bound stalled transport sends, wire fresh live identity/policy/watchdog
startup, and reconcile manual panel/CLI plus VM-console/bootstrap/legacy access.
Then perform reviewed activation and a bounded live experiment with current
screenshots and independent observation. Do not claim the active VM is already
protected by the new queue/watchdog. See
[watchdog validation](validation/navigation-watchdog-cleanup-2026-10-21.md).
Evidence: artifacts/navsched02b-20261021-01/evidence/. No independent reviewer,
commit, push, global settings or unrelated-project edits are claimed.

## Historical NAV-SCHED-02A: dispatch admission implemented offline

Joey approved starting the next integration after the live RIFT-Lab-1 status
check. The queue now has cooperative cross-process dispatch fencing and the
native gateway/session has an optional startup admission policy. Checks occur
at the actual send point, after queued-action/send-lock waits. STOP/release and
status bypass experiment admission; STOP/release invalidate older queued work.
No SQLite transaction remains open during transport send/reply waiting.

Focused acceptance passed **122 tests**, including **27 new fake-guest/fence
cases**. The isolated full gate passed **364 C# tests, 243 Python tests, 108 Lua
checks and 22 Lua/C# cases**, with a zero-warning Release build, native synthetic
smoke, deterministic replay and 269 relative links. Full-gate job:
`navsched02-full-gate-v2-20261021-01`. Source/test changes are preserved with
hash guards; final documentation additions receive separate link checks.

**Not live-enabled.** The current host/guest/configuration were not restarted,
deployed or armed, and no game input was sent. The native target baseline was
connected, foreground, idle/disarmed, with no recovery or sampled held input.
That is not a screenshot review or a new movement/navigation result.

Next: bind policy to fresh exact live identities; implement watchdog-driven
STOP, in-flight release reconciliation and evidence-backed cleanup; reconcile
manual panel/CLI and VM-console/bootstrap/legacy paths; qualify stalled sends.
Only then enable and validate one bounded live experiment. Do not treat the
admission seam alone as completed live coordination. See the
[dispatch validation and remaining gates](validation/navigation-dispatch-fence-2026-10-21.md).
Evidence: `artifacts/navsched02-20261021-01/evidence/`. No independent workers
or reviewers were launched; no commits, pushes or unrelated-project edits.

## NAV-SCHED-01: offline experiment access queue

Joey requested concurrent A/B/C navigation research with intelligent queuing for
conflicting live-client access. The [access queue roadmap](planning/navigation-access-queue.md)
now has a standard-library Python/SQLite core and CLI, durable requests and audit
records, priority aging, dependencies, atomic multi-resource reservations, bounded
leases, stale-token rejection, and cleanup-required handoff. This is experiment
coordination, not a new gameplay controller or a claim of native pathfinding.

Focused validation passed: 42 queue tests plus 53 existing native host/client/VM
helper tests (95 total). Tests include eight competing threads, six independent
processes, abrupt worker exit, transaction interruption/rollback, restart, stale
epochs, negative cleanup evidence, and heartbeat hard deadlines. These are offline
fixtures, not AI agents or live game trials.

Full repository validation passed: 364 C# tests, 216 Python tests (including the
42 new queue cases), 108 Lua checks, 22 Lua/C# cases, zero-warning Release, locked
restore, native synthetic smoke, formatting, deterministic replay, and 266 relative
links. Log: `artifacts/navsched-20261021/full-gate-01.log`; generated evidence:
`artifacts/validation/20261021T133445Z-4c3b1dd5`. Final documentation-only updates
receive separate link/whitespace checks; source/test bytes match the full gate.

Next: enforce leases in the actual native control gateway and every conflicting
control path, with an immediate STOP/release path and fake-guest acceptance before
any separately approved bounded live experiment. The queue currently cannot stop
or fence a caller bypassing it. No host restart, guest deployment, VM operation,
live game input, RRE edit, or independent worker launch occurred in this increment.

## Camera responsiveness and actual window blur

The [camera/focus pass](validation/camera-tracking-focus-2026-10-20.md)
reduced camera-only pulses to 20 ms, retained 100 ms movement, and limited
pending camera motion to one bounded action. Release/blur discard it immediately.
Nine actions per camera mode visibly changed the view; measured button intervals
were 21.84–38.73 ms. This improves pulse cadence, not a claim of continuous
frame-by-frame tracking or one-to-one camera mapping.

Actual physical Edge Alt-Tab tests now verify window-blur STOP, both while
armed and with a browser drag held. Visible feedback and native logs agree:
disarmed, idle, no recovery, no sampled input down. The native pulse completed
before blur; guest foreground loss mid-pulse remains unqualified live.

Full gate passed: 364 C# tests, 174 Python tests including 18 async panel
scenarios, Lua contracts, zero-warning Release, native smoke and repository
checks. Evidence: `artifacts/validation/20261020T173733Z-c655e828`.
Two gate failures also led to narrow native-capture process-exit hardening and
a disposable-process initialization fix. The deployed control agent is unchanged;
the restarted host (PID 43936) serves the revised panel using
`artifacts/native-usability-20261020/host.json`.

Next useful work: longer human comfort checks if needed, then information
discovery. Do not repeat the basic camera/zoom or real window-blur baselines
without a new reason. Continuous guest-held camera streaming would require a
separate bounded lifecycle design; it is not necessary for the current trials.

## Native control usability and session cleanup

The [usability pass](validation/native-control-usability-2026-10-20.md)
inspected the actual RIFT bindings and camera settings without changing them.
Browser trials demonstrated strafe, both camera drag modes, reversible zoom,
release cleanup, horizontal-wheel suppression, and preserved action feedback.
Computer Use could inspect VMware but did not reliably deliver menu input;
the repository-owned VM-specific console helper completed that inspection.

Fixed pending ARM/STOP races, duplicate arm submission, stale queued input and
responses, late Pointer Lock grants, surface-focus release, shortcut handling,
and status overwriting action evidence. The guest now invalidates old review
authorization on STOP, recovery, and replacement capture. A live page-exit
failure led to keepalive on every STOP; the corrected trial acknowledged STOP
0.481 seconds after ARM and left the guest disarmed with no sampled input down.

Full gate passed: **364 C# tests**, **174 Python tests** including 14 executable
async panel scenarios, 108 Lua assertions, 22 Lua/C# cases, zero-warning Release,
native smoke, locked restore, formatting/module checks, and deterministic
replay. Evidence: `artifacts/validation/20261020T161445Z-98004030`.
The deployed native executable matches that gate. Active configuration:
`artifacts/native-usability-20261020/host.json`; receiver
`d26484f41ed34c9da6911d465530bdf9`. Final status: connected, disarmed, idle,
no recovery or sampled input down. Temporary bootstrap stopped.

Next authorized work can resume information discovery. Longer human usability,
live window-blur qualification outside the in-app tab-switch behavior, smooth
continuous camera tracking, numerical camera calibration, other builds, and
fullscreen remain open. Do not repeat completed basic movement/zoom trials
without a new reason.

## Native wheel zoom fixed and verified

The [zoom validation record](validation/native-zoom-2026-10-20.md) closes the
remaining wheel-control gap in the identified RIFT-Lab-1 windowed session.
Joey confirmed physical-wheel zoom works. The old native insertion path still
produced no visible zoom; targeted `WM_MOUSEWHEEL` dispatch produced reversible
zoom out/in on the final deployed binary. Four static ground patches returned
to their original pixel positions after the opposite notch.

The native agent checks exact process/window/foreground/client geometry,
dispatches once with a 100 ms timeout, and never retries an unknown result.
The panel reports dispatch separately from observed zoom. Existing movement,
camera drag, review/arm, and release behavior remain intact.

Full gate passed: **358 C# tests**, **173 Python tests**, 108 Lua assertions,
22 Lua/C# cases, zero-warning Release build, native smoke, locked restore,
deterministic replay, formatting and module checks. Evidence:
`artifacts/validation/20261020T131932Z-22b4af08`. The deployed executable is the
exact full-gate published binary. Native host/guest remain connected, disarmed,
idle, with no pending release or sampled input down; bootstrap server stopped.

Next useful work is sustained human panel usability and further information
discovery. Numerical camera calibration, other builds/fullscreen, optional
Pointer Lock outside Codex, and hard-crash cleanup remain unqualified. Do not
repeat completed S/A/D or wheel baselines without a new reason.

## Earlier native control follow-up: browser drag and timing

The [follow-up record](validation/native-vm-controls-followup-2026-10-20.md)
documents the latest improvement set. The Codex browser rejected Pointer Lock;
the panel now defaults to bounded click-and-drag camera input, which reached
the guest and visibly changed the view. Pointer release cancelled the final
pulse, released the button, and left its result visible alongside release
feedback. Camera modes, review countdown, expiry feedback, and mode-change
stops are explicit.

The hold budget now includes setup after the first press. Completed 100 ms
trials measured 101.97–113.96 ms button intervals in this small sample.
Cursor preparation avoids unnecessary warps, rejects existing button-down
state or insufficient client space, and never restores the cursor after input.
Status includes read-only Windows input-state diagnostics.

Final full gate: **336 C# tests** (274 portable, 62 Windows), **172 Python
tests**, 108 Lua assertions, 22 Lua/C# cases, zero-warning Release build, native
smoke, locked restore, deterministic replay, formatting and module checks.
Evidence: `artifacts/validation/20261020T125211Z-934ab6e9`; 251 links checked.
The final deployed executable matches the full-gate published binary.
Native host/guest remain connected and disarmed, with no pending release or
sampled input down. Temporary bootstrap service is stopped.

At this earlier checkpoint, wheel zoom was unresolved. The subsequent physical
baseline and native message-path fix are recorded above. The historical
follow-up record preserves the earlier negative observations.

## Initial native supervised movement and camera controls

The [native control roadmap](planning/native-vm-control-roadmap.md) is
implemented with recorded validation limits. The repository now owns its
guest-local input agent, persistent host connection, operator panel, CLI,
bounded executor, and VM bootstrap/capture helper. The recommended control path
does not import or run original RiftReader source. See
[usage](reference/native-vm-controls.md) and the
[live record](validation/native-vm-controls-2026-10-20.md).

On RIFT-Lab-1, reviewed trials demonstrated S/A/D, W+Q, left camera orbit, and
right yaw/pitch; an earlier native trial demonstrated W. Emergency stop
interrupted a 250 ms action, acknowledged in 39.19 ms, and released the key.
Idle host reconnect cleared an armed session. The final host/guest remain
available, disarmed, with no pending release. The panel was opened for review.
V1 receiver/observer and the temporary bootstrap server are stopped.

Wheel zoom remains unverified despite successful insertion in both directions.
One camera-button interval missed the proposed ±20 ms timing target.
Numerical camera calibration, fullscreen capture, sustained human Pointer Lock
usability, and hard-crash cleanup are unqualified. Next priority is a human
panel usability pass and binding-aware wheel diagnosis, then further field
discovery. Do not repeat the completed S/A/D baselines as discovery.

Final full gate passed: **315 C# tests** (271 portable, 44 Windows), **168 Python
tests**, 108 Lua assertions, 22 Lua/C# cases, zero-warning Release build, native
smoke, locked restore, deterministic replay, formatting/module checks, and
246 relative links. Evidence: `artifacts/validation/20261020T121433Z-4e11a754`.
The final published hash matches the guest timeout-fix binary. A 35-second idle
review and brief panel keyboard/release test passed after deployment.

## Earlier supervised movement-control parity work

The [movement-control parity roadmap](planning/movement-control-parity-roadmap.md)
now has separate successful 100 ms S/A/D trials on Joey's selected RIFT-Lab-1,
with fresh receiver/observer identity, reviewed screenshots, release delivery,
and advancing independent API samples. S changed position; A/D produced opposite
visual viewpoint rotations with unchanged XYZ and confirmed turn bindings.
Heading/angle remains unmeasured. The controller is stopped with no pending
release. See the [October 20 record](validation/movement-parity-2026-10-20.md).
Do not repeat these baselines on resumption; reacquire current identity for any
new experiment. Next useful discovery remains changed-state health/resource
capture using the completed targeted-audit tools.

October 20 full gate passed: 273 C# tests, 121 Python tests, 108 Lua assertions,
22 Lua/C# cases, zero-warning Release build, native synthetic smoke, locked
restore, replay, formatting/module checks and 229 links. Evidence:
`artifacts/validation/20261020T105058Z-83f84b40`. Older verification sections
below describe their own earlier milestones.

## Direction and completed scope

RiftReader2 is an independently developed hybrid Lua addon plus modular .NET
application. Keep it a practical personal research tool. V1 remains unchanged
reference material and selected lab infrastructure. See [architecture](architecture.md)
and [roadmap](planning/implementation-roadmap.md).

Steps 0–6 and the additionally requested memory-discovery feature are implemented
within their recorded limits:

- Five production modules, pinned .NET 10, strict configuration, and one validation gate.
- Content-pinned replay, motion analysis with explicit gaps, and durable output.
- First-class Lua producer/C# decoder with shared executable contracts.
- Nonce-bound addon transport with freshness and session/reload invalidation.
- Bounded read-only native capture and a durable field catalog/qualification workflow.
- One supervised movement/turning pulse with reviewed screenshots, exact VM/game
  binding, stop/release recovery, and before/after API evidence. See
  [experiment usage](reference/guarded-experiments.md).
- Read-only memory maps and bounded snapshots, typed value/pattern searches,
  snapshot comparisons, RVA-rooted reverse pointer discovery, and live chain
  resolution. Uses existing modules, no new projects or packages. See
  [memory discovery](reference/memory-discovery.md).

Git author remains repository-local `360madden <360madden@gmail.com>`; branch
`codex/modular-foundation`. Use Git for current commit/worktree state.

## Latest verification

The earlier native-player-field discovery pass was **incomplete at Joey's
handoff request**; a subsequent live restart and field sweep is recorded below. One bounded live capture resolved `[rift_x64+0x32E0200]` and found
float32 XYZ at owner offsets `0x320/0x324/0x328`, within 0.004 of fresh typed Lua
values in one stationary sample. The historical nearby health offsets failed.
A supervised 100 ms forward pulse completed with release and newer API
coordinates, but no post-movement native capture or game restart was performed.
No gameplay field was qualified. See the [resumption record](validation/native-player-fields-2026-10-19.md)
for exact identities, evidence, candidate paths, and the next steps.

This pass changed documentation only; the temporary capture helper and raw
evidence remain under ignored `artifacts/field-discovery/`. The original DVD is
restored and connected; the temporary GuestObserver, host receiver, and watcher
were stopped. RIFT remains logged in. Documentation/link/Git checks apply to
this handoff; the full application gate below belongs to the preceding build.

The final combined gate passed **238 C# tests** (225 portable, 13 Windows),
**21 Python tests**, 108 Lua assertions, 22 actual Lua-to-C# cases, locked restore,
zero-warning Release build, formatting/module checks, deterministic motion and
catalog replay, the published native smoke, and 198 relative links before final
handoff edits. Evidence: `artifacts/validation/20261019T052736Z-c7039e2e` and
`artifacts/memory-validation/full-gate.log`.
All 196 links in the final documentation passed a separate check.

The [memory runtime record](validation/memory-discovery-2026-10-19.md) covers the
same exact published bundle as the full gate, SHA-256
`17A1C90E5EB5864F314DE9B6218DA6FB685A15E910E020B3CCE8029EBF63B9EC`.
In RIFT PID 11620 it mapped 8,281 readable regions, captured/repeated the header,
retained unreadable-memory failures, rejected wrong epoch/build and overwrite,
and followed the PE ImageBase pointer at RVA `0x1B8` back to `MZ`. All four
portable discovery commands processed these exact runtime snapshots. This is a
real RIFT acquisition/pointer check, not a player-object or gameplay-field claim.

The [experiment record](validation/experiments-2026-10-19.md) covers a supervised
100 ms `w` pulse with key-up, matching identity, and newer ReaderBridge API
coordinates, plus identity/duplicate rejection and stop-before-input. The final
adapter also has tested retry handling for transient post-release unavailability;
the successful live trial's retained hashes identify the preceding adapter revision.

Independent review checked native rights, identity/failure provenance, strict IO,
bounds, pointer/work limits, and stop/release behavior. The original DVD is
restored, temporary observer/receiver processes are stopped, and RIFT remains
logged in. No V1 source or global configuration changed.

Earlier records separately cover [addon recovery](validation/restart-recovery-2026-10-18.md),
[native process restart](validation/native-capture-2026-10-19.md),
[fixed wall replay](validation/wall-replay-2026-10-19.md), and
[catalog semantics](validation/field-catalog-2026-10-19.md). They identify their
own inputs/builds and do not requalify this new bundle for every recovery scenario.

## October 19 resumed evidence review

Two later **previously retained** native reports (05:57 and 06:00 UTC) were found
in ignored `artifacts/field-discovery/runs/`, after the earlier 05:45 capture.
Both independently reread the root and show post-movement XYZ within 0.004 of
fresh typed Lua values in the same RIFT process/build as the original capture.
A fresh 08:22 UTC host receipt confirmed the same live game process and Lua
coordinates, but did not include a fresh native capture. No new movement or
RIFT restart was performed in this review. The VMware CD/DVD configuration
currently selected the field-lab ISO; this was observed, not changed.

The new [native position evidence reviewer](reference/native-field-evidence.md)
replays all three reports, pins source bytes/hashes, checks exact game/observer
identities and root-owner bytes, measures XYZ agreement, and distinguishes the
first capture's **unrecorded** root stability reread from the later verified
ones. Its output is `movement-consistent-stability-unverified` with exactly one
process epoch, `candidate-only`, and no restart/update qualification. Local
review: `artifacts/field-discovery/candidate-review-20261019.json` (ignored).
The reviewer has a dedicated regression suite and is included in the full
`validate.ps1` gate. See the [updated live handoff](validation/native-player-fields-2026-10-19.md).

The resumed full repository gate passed on October 19: 238 C# tests,
40 Python tests (including 19 for the new reviewer), 108 Lua assertions,
22 Lua-to-C# cases, zero-warning Release build, locked restore, native
smoke, deterministic replay, formatting checks, and 208 relative links.
Evidence: `artifacts/validation/20261019T083341Z-16701712` (ignored).

## October 19 live restart and health candidate sweep

An additional bounded guest capture at 08:54 UTC used the existing read-only
field-lab executable and fresh typed Lua in game PID `11620`. The report at
`artifacts/field-discovery/runs/d8d0c66fdb954d6590962e529f3858a3/report.json`
(SHA-256 `2D2120DCC8E2986BB284F3401B6EBBB7E49BBC0790E3B4AD1E3A144910B676B9`)
scanned 1,073,741,824 bytes with zero read failures and 126 matches for health
18,208 (119 int32, 7 float64). It hit the byte limit and is not exhaustive.

The guest game then exited via its ordinary in-game Exit Game menu; a fresh
GuestObserver report showed zero game processes and foreground Glyph. Glyph
restarted the same RIFT build without sign-in, and Atank re-entered the world.
The new game PID `8356` started `2026-10-19T09:11:06.5141458Z`
(UTC ticks `639279978665141458`), replacing PID `11620`
(UTC ticks `639279813293755454`). The Lua observer stayed alive and its
typed generation reset from 1 to 2, with fresh advancing values.

A second independently bounded read-only native capture at 09:13 UTC resolved
the same root RVA `0x32E0200` with a successful root reread, now to a
**different** session owner `0x220BF9406A0` instead of `0x216ECFE06A0`.
The resulting XYZ `(7296.40381, 876.31891, 3054.37769)` matched fresh
Lua `(7296.39990, 876.32001, 3054.37988)` within 0.004. The source is
`artifacts/field-discovery/runs/4ebbe9ee91c148c4a05466ebb9049d25/report.json`,
SHA-256 `07DB7E70D98EA102FE0939A9CD89C1153FA8A0D0318B5E431B90D3BC3766415F`.
This is **observed same-build cross-process-epoch locator recovery**, not
semantic qualification or update survival. A separate invalid-old-epoch
request was not run in this session.

The new capture scanned 977,739,776 bytes with zero read failures and stopped
at 128 exact health matches. The tracked
[native field reviewer](reference/native-field-evidence.md) now also validates
recorded health-hit contexts and clusters and distinguishes same-build
cross-epoch candidate evidence from actual qualification. The health review
produced 111 clusters and no authoritative health/resource locator. Health
was 18,208/18,208 and raw power 100 before and after both scans; there was
no changed-health reference to distinguish cached values. Full raw captures,
reviews and screenshots stay under ignored `artifacts/field-discovery/`.
See [the chronological validation record](validation/native-player-fields-2026-10-19.md).

The full repository validation passed again on October 19, including **238 C#
tests, 58 Python tests** (37 native-field reviewer tests), 108 Lua assertions,
22 actual Lua-to-C# contract cases, locked restore, a zero-warning Release
build, published native synthetic-process smoke, deterministic replay,
formatting/module checks, and 210 relative links. Local gate evidence:
`artifacts/validation/20261019T091919Z-2dba17e0` (ignored). No V1 source or
RIFT executable was modified; the RIFT-Lab game was relaunched normally.

## October 19 offline cross-epoch health structure comparison

The new `--compare-health-hits` replay in
[the field evidence guide](reference/native-field-evidence.md) checks the
existing 08:54 and 09:13 raw reports against each other without touching the
live game. Both reports have different PID/start epochs but the same build,
player, and unchanged typed health/max `18208/18208` and power `100`.
Only validated int32 marker layouts are compared; no absolute heap address
is treated as a portable locator.

Of 104 and 111 recorded health-hit groups, **10 and 7** respectively
contained informative multi-marker layouts. Exactly one layout recurred:
**8 instances before restart and 5 after** with repeated health, power and
independently observed level `45` values at the same relative offsets.
That multiplicity argues against assuming any instance is a unique field.
The ignored replay report is
`artifacts/field-discovery/health-cross-epoch-shapes-20261019.json`
(SHA-256 `6C3CD09B59F34F92A78B42D85DEF677A31B5C3A595C443E0EAA37E413C9E81BD`).
It records `candidate-only`, no tested changed-state values, and no
qualified restart or update survival for health. The comparison is bounded,
deterministic, and covered by focused tests. No live game changes occurred.

The full October 19 gate passed with 238 C# tests, **73 Python tests**,
108 Lua assertions, 22 actual Lua-to-C# contract cases, a zero-warning Release
build, native synthetic smoke, locked restore, replay, formatting checks, and
212 relative documentation links. Evidence:
`artifacts/validation/20261019T120612Z-21633586` (ignored).

## Limits and next useful work

No native position, health/resource, combat, cast, cooldown, or ability field is
qualified yet. Memory hits and chains are candidates. Use Lua/API observations
as reference, then record field meaning, units, locator/build applicability,
contrary evidence, and restart/update checks in the [catalog](reference/field-catalog.md).
The next task is to gather controlled **changed-state** health and raw resource
observations, capture only relevant regions, and distinguish true fields from
copied/cached structures. Measure reacquisition over additional restarts and
separately check old-epoch request rejection for the specific field chain.
Always reacquire process/session/build identity; never reuse heap addresses.
Update survival requires a different executable build and independent evidence.
Use the saved replay and catalog rather than repeating completed baselines.

Snapshot reads are sequential, capped at 64 MiB per explicit request, and are
not atomic. Pointer discovery searches selected bytes, 8-byte-aligned x64 slots,
main-module roots, depth up to four, and nonnegative offsets up to 4,096. Results
report truncation. Encoded pointers and other-module roots are not supported.
A process restart requires fresh inspection and explicit requests; build changes
require separate validation. Large scans have not been benchmarked in RIFT.

Experiments retain timing uncertainty: host/guest skew is unmeasured, so their
API samples support coarse before/after comparisons, not precise motion timing.
Mid-hold stop, hard crash, snapshot restore, and update recovery remain unqualified
in RIFT. Sending key-up is not proof of game key state. Dedicated navigation,
combat, and casting automation remain outside this repository.

The foundation implementation is complete; the native position candidate has
same-build restart evidence, but semantic catalog qualification, health/resource
discovery and update recovery remain unfinished. Keep versioned files; there is no
measured reason to add the roadmap's optional SQLite index. Routine fixtures,
field entries, and documentation can use cheaper models with the same gate;
identity, native IO, pointer semantics, and input control still warrant strong review.
