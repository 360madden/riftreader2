# RiftReader2 Casting command service

Version 0.5.0 loads `commands.lua` before `main.lua`. It is the CLI-first service
shared by the addon's slash command, compact GUI and other loaded addons. It does not click a restricted
frame, cast an ability, send game input or create/clear an independent STOP
latch. Existing guarded native activation of protected frames remains a
separate action backend; the service does not bypass or replace it.

The module exports `private.CastingCommands`. `main.lua` creates the service after
its model and survival callbacks exist, installs the global API, and routes the
GUI's exact ability selection and Record button through the same operations:

```lua
local service = private.CastingCommands.Create({
    snapshot = function() return currentSummary end,
    listLearned = function() return model:Abilities() end,
    selectAbility = function(id) return selectAbility(id) end,
    record = function() return model:Begin() end,
    trialStatus = function() return projectedTrialStatus end,
    survival = function(action, args) return delegateSurvival(action, args) end,
    stopStatus = function() return existingStopStatus end,
})
private.CastingCommands.InstallGlobal(service)
```

Callbacks use the existing Lua convention: mutations return `true, value` or
`false, reason`; summary callbacks return a bounded table or `nil, reason`.
`record` should call the observation model directly and must not depend on the
dashboard being visible. `survival(action, args)` is invoked only for `setup`,
`slot`, `status` and `clear`. `stopStatus` is read-only.

## Structured API

Other loaded addons can use the versioned global:

```lua
local result = RiftReader2CastingAPI.Execute({
    schemaVersion = 1,
    requestId = "caller-17",
    command = "select",
    abilityId = "A0123456789ABCDEF",
})
local status = RiftReader2CastingAPI.Snapshot()
```

Every result includes `schemaVersion`, `serviceVersion`, `command`, optional
`requestId`, `accepted`, `status`, `reason`, `result`, `gameActionSent=false`
and `effectStatus="not-performed"`. Acceptance means the requested query or
configuration was accepted. It never claims that an ability was activated or
that a gameplay effect occurred.

Commands are:

- `capabilities`
- `status`
- `list` with optional `page` and `pageSize` (maximum 25)
- `select` with one exact, case-sensitive `abilityId`
- `record`
- `trial-status`
- `survival` with `action` and bounded `args`

Learned-ability output is capped at 1,024 entries. IDs and arguments are literal,
bounded strings; pages, input length, nesting and returned table size are also
bounded. Status callbacks should return summaries rather than raw trial sample
arrays. Resource summaries are class-neutral and may contain Power, Mana, Energy
or other actually observed model fields.

## Text command

`private.CastingCommands.DispatchText(service, text)` uses the same dispatcher:

```text
status
list 1 8
select A0123456789ABCDEF
record
trial
survival status
survival slot 1 A0123456789ABCDEF
json status
```

Aliases are `help`/`commands` for capabilities and `abilities` for list. A
leading `json` marks the structured result with `outputFormat="json"`.
`private.CastingCommands.EncodeResponse(result)` supplies the bounded encoder
used by the slash handler and preserves command arrays, including empty arrays.

Actual in-game examples are:

```text
/rr2cast status
/rr2cast list 1 8
/rr2cast select A0123456789ABCDEF
/rr2cast record
/rr2cast trial
/rr2cast capabilities
/rr2cast survival status
/rr2cast json status
```

There is currently no external OS-to-RIFT slash-command transport. External
game actions continue to use the existing guarded action backend rather than
injecting shell text or inventing a new command channel.

## Passive player combat history

After an explicit survival nonce bind, each `RR2SURV1` frame carries an
additive `combatLatch` object with `schemaVersion=1`. Binding alone enables
observation. No target, learned ability, slot setup, trial, or cast is needed.
The existing selected-attacker `lastIncoming` receipt retains its own scope
and two-second expiry. Older frames can lack the entire latch.

The latch is scoped to the enclosing `sessionId`, `epoch`, and `playerId`.
Check the latch's own `playerId` and `boundAt` against that generation.
All clocks are in `Inspect.Time.Frame` seconds. Each counter starts at zero
for a valid new binding. Changing selection, regaining full HP, or rolling
over the eight retained frames does not reset the counters.

| Fields | Meaning |
| --- | --- |
| `attackSequence`, `lastAttack` | Counts player-directed damage and avoidance callbacks including zero damage and unknown casters. Latest record has `kind`, `clock`, and optional `caster`. Several notifications may describe one attack. |
| `precedingDamage` | Optional single-publication record of positive Damage immediately followed by Dodge, Miss or Block. It has the damage callback's fields and its original `sequence`, one less than `attackSequence`. |
| `latestAttacker`, `previousAttacker` | Two most recent distinct known non-self casters, each with `caster` and `clock`. An unknown caster never inherits a prior ID. |
| `deathSequence`, `lastDeathClock` | Death notifications whose target is the player. |
| `engagementSequence`, `lastEngagementClock` | Sampled transitions into combat, including an initial observed true value. |
| `deadSequence`, `lastDeadClock` | Sampled transitions to dead, tracked separately from death callbacks. |
| `playerCombatObserved`, `playerDeadObserved` | Availability of the corresponding `playerCombat` and `playerDead` booleans. Missing values remain unknown. |
| `uncertainSequence` | Sticky count of observation failures such as missing state, invalid identity or clock, and callbacks with an unusable recipient. |
| `failureSequence`, `sparseSequence` | Additive breakdown of `uncertainSequence`. Older frames without both counters cannot separate the two cases. |
| `eventHooksAttached`, `coverageConfirmed` | Registration outcome and event coverage are separate. Coverage remains false pending independent live validation. |

Registration covers Damage, Miss, Immune, Resist, Dodge, Parry, and Death,
plus Block and Absorb if exposed. The addon counts only callbacks it receives.
It samples combat and death state during the readout, so short transitions
between samples may escape observation. A missing latch, positive hazard or
uncertainty count, failed hook, changed identity, stale or regressing stream,
or unverified coverage must never provide movement clearance. Consumers must
check source freshness independently. A clear, reload or clock reset breaks
continuity and requires a fresh nonce. Repeating the current bind preserves
the latch. The wire grants no input authority.

The sparse count advances once per readout with at least one omitted combat
or death flag only if a second raw unit-detail read agrees on the owner,
flags and positive, bounded health. A malformed value, failed lookup, invalid
clock or unassignable recipient counts as a failure. Both counters persist
across polls. Neither sparse data nor an unchanged count proves absence of
combat. The sum must equal the original uncertainty count.

`lastAttack.damage` retains a finite nonnegative Damage amount when present,
including zero. A direct lookup of the callback's caster adds `casterStatus`
as `observed`, `unavailable`, or `malformed`. Only a matching identity can
provide `casterRelation`, `casterLevel`, `casterType`, or `casterPlayer`.
Absent fields remain unknown. An absent player flag never proves an NPC.
An incoming notification still increments its counter if the caster or its
detail is unavailable. No selection or targeting is performed.

`precedingDamage` requires exactly two incoming notifications since the last
publication, with the same observed caster and matching detail fields. Both
callback clocks are retained. The latest callback and all counters keep
their original meanings. An oversized frame drops this optional record first.
It never carries over to the next publication. Consumers must observe both
new notifications in one gap-free frame transition and age the original
damage event. Neither an avoidance event alone nor a historical baseline
identifies new damage. The two notifications need not describe a single hit.

### Observed outgoing damage

The same nonce-bound `combatLatch` also exposes `outgoingSequence` and
`outgoingUnavailableSequence`. Both start at zero. `outgoingSequence`
advances only on finite positive Damage notifications from the bound player
to a different unit whose current API detail matches the recipient ID and
reports `relation="hostile"`. Selection and key state play no role. Any
unusable player damage amount, unresolved hostile recipient, or unverified
ability mapping advances `outgoingUnavailableSequence`. Unknown hostility
leaves the previous record in place. A known hostile hit with unresolved
ability still advances the damage counter and omits both ability fields.

`lastOutgoing` retains the latest qualifying hit across frame rollover.
`sequence`, `clock`, `caster`, `target`, `relation`, and `damage` refer to
that one notification. `abilityId` and `abilityName` appear together only
after matching the event to `Inspect.Ability.New.Detail`. An explicit
`abilityNew` must match the returned `idNew` or its `id` fallback. Without
`abilityNew`, the API may map a legacy `ability` to that ID. The ID begins
with uppercase A followed by 1–16 hexadecimal digits. Any supplied event name
must agree with the API name. A key-4 dispatch, name alone, unrelated hit,
miss, or zero damage cannot establish a Sweeping Strike hit.

`firstSequence` and `firstClock` start a group of consecutive positive
observations with the same resolved ID and name. The window ends 0.25
source seconds after its first hit, inclusive. `targets` maps each unique
recipient ID to true. `distinctTargets` equals the number of entries.
After eight distinct recipients, a new ID sets `targetOverflow=true` and
the count becomes a lower bound. The latest `target` may then be absent
from the set. The group describes observed recipients only. It cannot prove
one cast, key delivery, input causality, or a complete target count.

Consumers must compare advancing source frames in the same generation,
require a new group beginning after their baseline, and reject incomplete
or ambiguous evidence, including increases in the unavailable or uncertainty
counters. These observations confer no movement or combat authority.

### Optional Sweeping Strike observation

`frame.sweepingStrike` reports `status` as `learned`, `absent`, `ambiguous`,
or `unavailable`. The producer searches the full learned catalog for the
exact name and rechecks the current ID and name before publishing
`abilityId` and `abilityName`. `catalogAt` is the catalog source time,
less than two seconds before `sampledAt`, the current frame time. The
observation is omitted first if the frame exceeds the 8,192-byte budget.
No historical ID, selected target or ability setup is required.

`readiness` defaults to `unknown`. A `candidate` requires explicit
`currentCooldownRemaining=0`, `currentCooldownExpired=true`,
`currentCooldownPaused=false`, `passive=false`, `unusable=false`,
`outOfRange=false`, and observed player power at least `costPower`.
A positive remaining cooldown, paused cooldown, restrictive flag, or
insufficient power yields `blocked`. Missing fields stay absent, including
range information without a target. This observation cannot establish
key binding, area coverage, cast success, or permission to act.

The optional detail extension carries `power` when available, `castStatus`
from the same readout, and `detailMalformed`. Malformed fields cannot yield
a readiness candidate. Active casts, an explicit autoattack, or a positioned
ability block readiness. A candidate also requires an explicitly idle cast.
Missing cooldown evidence remains unknown even with sufficient power.
