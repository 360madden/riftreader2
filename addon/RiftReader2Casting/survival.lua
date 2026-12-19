-- RR2SURV1 is an outbound, nonce-bound observation from the Casting dashboard.
-- Control commands bind/read the wire or configure its existing restricted
-- cast frame out of combat. Actual game actions require activating the frame.
local info, private = ...
local S = {}
private.Survival = S
local PREFIX, SUFFIX = "RR2SURV1|", "|ENDRR2SURV1"
local PAGE_SIZE, MAX_BYTES = 8, 8192
local nonce, epoch, sequence, lastClock, nextPublish, page = nil, 0, 0, nil, nil, 1
local api, model, selectAbility, controls, prepareSlot, canSetup, cache
local setupCleanupPending=false
local bytes = {}
local lastEvent, lastPositiveEvent, eventSequence = nil, nil, 0
local positives = {}
local lastIncoming, incomingSequence = nil, 0
local lastDeath, deathSequence = nil, 0
local EVENT_MAX_AGE = 2
local POSITIVE_MAX_AGE = 5
local DEATH_MAX_AGE = 5
RiftReader2SurvivalFrames = bytes
RiftReader2SurvivalWire = nil

local function invoke(fn, ...)
    if type(fn) ~= "function" then return nil end
    local ok, value = pcall(fn, ...)
    if ok then return value end
end
local function finite(v) return type(v) == "number" and v == v and math.abs(v) < math.huge end
local function text(v, maximum)
    return type(v) == "string" and #v > 0 and #v <= maximum and not string.find(v, "[%z\1-\31]") and v or nil
end
local function project(raw, nums, strings, bools)
    local out = {}
    if type(raw) ~= "table" then return out end
    for key in string.gmatch(nums, "%S+") do if finite(raw[key]) then out[key] = raw[key] end end
    for key in string.gmatch(strings, "%S+") do out[key] = text(raw[key], 128) end
    for key in string.gmatch(bools, "%S+") do if type(raw[key]) == "boolean" then out[key] = raw[key] end end
    return out
end
-- Passive, player-only history. Never depend on selection, an ability, a trial,
-- or the short-lived, selected-attacker lastIncoming receipt.
local latch, latchClock, hooksAttached, continueHits
local publishedAttacks = 0
local function unitId(value)
    if type(value)=="string" and #value==17 and value~="u0000000000000000"
            and value:match("^u%x+$") then return value end
end
local function bindSession(value)
    nonce, epoch = value, epoch+1
    publishedAttacks = 0
    local p = unitId(invoke(api.Unit.Lookup,"player"))
    local at = invoke(api.Time.Frame)
    latchClock = finite(at) and at >= 0 and at or nil
    continueHits = false
    local initialFailure = (p and latchClock) and 0 or 1
    latch = {schemaVersion=1, playerId=p, boundAt=latchClock,
        outgoingSequence=0, outgoingUnavailableSequence=0,
        attackSequence=0, deathSequence=0, engagementSequence=0, deadSequence=0,
        uncertainSequence=initialFailure, failureSequence=initialFailure, sparseSequence=0,
        eventHooksAttached=hooksAttached==true, coverageConfirmed=false}
end
local function uncertain(sparse)
    continueHits = false
    latch.uncertainSequence = latch.uncertainSequence+1
    if sparse then latch.sparseSequence=latch.sparseSequence+1
    else latch.failureSequence=latch.failureSequence+1 end
end
local function sameGeneration(p, clock)
    if not latch.playerId or p~=latch.playerId or not latchClock or not finite(clock)
            or clock<latchClock then
        uncertain()
        return false
    end
    latchClock = clock
    return true
end
-- A bounded burst is a set of observed recipients, never proof of an input
-- or a single cast. Keep the first timestamp fixed so gaps cannot chain.
local function outgoingAbility(event)
    local source = api.Ability and api.Ability.New
    local key = event.abilityNew
    if key~=nil then
        if not text(key,17) or not key:match("^A%x+$") then return end
    else
        key = text(event.ability,128)
    end
    if not key or not source then return end
    local detail = invoke(source.Detail,key)
    if type(detail)~="table" then return end
    local id = text(detail.idNew or detail.id,17)
    local name = text(detail.name,128)
    if not id or not id:match("^A%x+$") or not name
            or (event.abilityNew~=nil and event.abilityNew~=id)
            or (event.abilityName~=nil and event.abilityName~=name) then return end
    return id,name
end
local function outgoingUnavailable()
    continueHits = false
    latch.outgoingUnavailableSequence = latch.outgoingUnavailableSequence+1
end
local function outgoingDamage(event,p,target,now)
    if not finite(event.damage) then outgoingUnavailable(); return end
    if event.damage<=0 then continueHits=false; return end
    local unit = invoke(api.Unit.Detail,target)
    if type(unit)~="table" or not unitId(unit.id) or unit.id:lower()~=target:lower()
            or unit.relation~="hostile" then
        outgoingUnavailable()
        return
    end
    local id,name = outgoingAbility(event)
    if invoke(api.Unit.Lookup,"player")~=p then uncertain(); outgoingUnavailable(); return end
    if not id then outgoingUnavailable() end
    target = "u"..target:sub(2):upper()
    local hit = latch.lastOutgoing
    latch.outgoingSequence = latch.outgoingSequence+1
    if not continueHits or hit.abilityId~=id or hit.abilityName~=name or now-hit.firstClock>.25 then
        hit = {caster=p,relation="hostile",abilityId=id,abilityName=name,
               firstSequence=latch.outgoingSequence,firstClock=now,
               targets={},distinctTargets=0,targetOverflow=false}
    end
    if not hit.targets[target] then
        if hit.distinctTargets<8 then
            hit.targets[target]=true
            hit.distinctTargets=hit.distinctTargets+1
        else
            hit.targetOverflow=true
        end
    end
    hit.sequence,hit.clock,hit.target,hit.damage = latch.outgoingSequence,now,target,event.damage
    latch.lastOutgoing = hit
    continueHits = id~=nil
end
-- Resolve the event caster directly, never through the current selection.
-- This optional lookup cannot suppress an already counted incoming event.
local function describeCaster(hit, event, p)
    if event.caster==nil then return end
    if not hit.caster then hit.casterStatus="malformed"; uncertain(); return end
    local d = invoke(api.Unit.Detail,hit.caster)
    if d==nil then return end
    if type(d)~="table" or not unitId(d.id) or d.id:lower()~=hit.caster:lower()
            or invoke(api.Unit.Lookup,"player")~=p
            or (d.relation~=nil and not text(d.relation,32))
            or (d.level~=nil and (not finite(d.level) or d.level%1~=0 or d.level<1 or d.level>255))
            or (d.player~=nil and type(d.player)~="boolean")
            or (d.type~=nil and (not text(d.type,17) or #d.type~=17 or not d.type:match("^U%x+$"))) then
        hit.casterStatus="malformed"
        uncertain()
        return
    end
    hit.casterStatus="observed"
    hit.casterRelation,hit.casterLevel,hit.casterPlayer,hit.casterType = d.relation,d.level,d.player,d.type
end
local function playerEvent(kind, event)
    if not latch then return end
    local p = unitId(invoke(api.Unit.Lookup,"player"))
    local now = invoke(api.Time.Frame)
    if not sameGeneration(p,now) then return end
    local target = type(event)=="table" and unitId(event.target)
    if not target then uncertain(); return end
    if target:lower()~=p:lower() then
        local caster = unitId(event.caster)
        if caster and caster:lower()==p:lower() then
            if kind=="damage" then outgoingDamage(event,p,target,now)
            elseif kind~="death" then continueHits=false end
        end
        return
    end
    if kind=="death" then
        latch.precedingDamage=nil
        latch.deathSequence = latch.deathSequence+1
        latch.lastDeathClock = now
        return
    end
    -- Absorbed, avoided, environmental and unattributed hits are all hazards.
    -- This counts notifications, not distinct damage applications.
    local caster = unitId(event.caster)
    local earlier = latch.lastAttack
    latch.precedingDamage=nil
    latch.attackSequence = latch.attackSequence+1
    latch.lastAttack = {kind=kind,clock=now,caster=caster,casterStatus="unavailable"}
    if kind=="damage" and event.damage~=nil then
        if finite(event.damage) and event.damage>=0 then latch.lastAttack.damage=event.damage
        else uncertain() end
    end
    if caster and caster:lower()~=p:lower() then
        if latch.latestAttacker and latch.latestAttacker.caster:lower()~=caster:lower() then
            latch.previousAttacker = latch.latestAttacker
        end
        latch.latestAttacker = {caster=caster,clock=now}
    end
    describeCaster(latch.lastAttack,event,p)
    -- Preserve a single positive hit followed by avoidance in this publication
    -- only. Do not replace the latest callback or infer that they were one hit.
    if latch.attackSequence==publishedAttacks+2 and earlier and earlier.kind=="damage"
            and earlier.damage and earlier.damage>0 and (kind=="miss" or kind=="dodge" or kind=="block")
            and caster and caster:lower()~=p:lower() and earlier.caster==caster and earlier.casterStatus=="observed"
            and latch.lastAttack.casterStatus=="observed" then
        for _,field in ipairs({"casterRelation","casterLevel","casterPlayer","casterType"}) do
            if earlier[field]~=latch.lastAttack[field] then return end
        end
        earlier.sequence=latch.attackSequence-1
        latch.precedingDamage=earlier
    end
end
local function attachPlayerEvents()
    hooksAttached = true
    -- Independent listeners leave the casting recorder and its filters intact.
    for _,name in ipairs({"Damage","Miss","Immune","Resist","Dodge","Parry","Death","Block","Absorb"}) do
        local kind = string.lower(name)
        local event = Event.Combat and Event.Combat[name]
        if event then
            local ok, result = pcall(Command.Event.Attach,event,function(_,value)
                if latch and not pcall(playerEvent,kind,value) then uncertain() end
            end,"RR2 player hazard "..kind)
            if not ok or result==false then hooksAttached=false end
        elseif name~="Block" and name~="Absorb" then
            hooksAttached=false
        end
    end
end
-- The readout copies only scalar values. Check raw missing fields again to
-- distinguish genuinely absent flags from malformed non-scalar API values.
local function sparseOnly(player)
    local d = invoke(api.Unit.Detail,latch.playerId)
    return type(d)=="table" and d.id==latch.playerId and player.id==latch.playerId
        and invoke(api.Unit.Lookup,"player")==latch.playerId
        and finite(d.health) and finite(d.healthMax) and d.health>0 and d.health<=d.healthMax
        and d.health==player.health and d.healthMax==player.healthMax
        and (d.combat==nil or type(d.combat)=="boolean")
        and (d.dead==nil or type(d.dead)=="boolean")
        and d.combat==player.combat and d.dead==player.dead
end
local function observePlayer(r)
    local player = r.player
    local owner = sameGeneration(r.playerId,r.clock)
    if not owner or type(player)~="table"
            or r.reason=="player-unavailable" or r.reason=="identity-changed"
            or (player.id and player.id~=latch.playerId) then
        if owner then uncertain() end
        latch.playerCombat, latch.playerDead = nil, nil
        latch.playerCombatObserved, latch.playerDeadObserved = false, false
        return
    end
    if player.combat==true and latch.playerCombat~=true then
        latch.engagementSequence = latch.engagementSequence+1
        latch.lastEngagementClock = r.clock
    end
    if player.dead==true and latch.playerDead~=true then
        latch.deadSequence = latch.deadSequence+1
        latch.lastDeadClock = r.clock
    end
    latch.playerCombatObserved = type(player.combat)=="boolean"
    latch.playerDeadObserved = type(player.dead)=="boolean"
    latch.playerCombat, latch.playerDead = player.combat, player.dead
    if not latch.playerCombatObserved then latch.playerCombat=nil end
    if not latch.playerDeadObserved then latch.playerDead=nil end
    if not latch.playerCombatObserved or not latch.playerDeadObserved then uncertain(sparseOnly(player)) end
end
local function clear()
    latch, latchClock = nil, nil
    nonce, lastClock, nextPublish, cache, sequence, page = nil, nil, nil, nil, 0, 1
    lastEvent,lastPositiveEvent,eventSequence=nil,nil,0
    positives={}
    lastIncoming,incomingSequence=nil,0
    lastDeath,deathSequence=nil,0
    for i = 1, 8 do bytes[i] = nil end
    RiftReader2SurvivalWire = nil
end
local function catalog(clock, playerId)
    if cache and cache.playerId == playerId and clock >= cache.sampledAt and clock-cache.sampledAt < 2 then return cache end
    local source = api.Ability and api.Ability.New
    local list = source and invoke(source.List)
    cache = {playerId=playerId, sampledAt=clock, ids={}, names={}, status="unavailable"}
    if type(list) ~= "table" then return cache end
    local details = invoke(source.Detail, list)
    for id in pairs(list) do
        if not text(id, 128) or #cache.ids >= 1024 then
            cache.ids, cache.names, cache.status = {}, {}, "invalid"
            return cache
        end
        table.insert(cache.ids, id)
        local d = type(details) == "table" and details[id] or nil
        cache.names[id] = type(d) == "table" and text(d.name,128) or ""
    end
    table.sort(cache.ids)
    cache.status = "observed"
    return cache
end
-- Optional full-catalog lookup. Never depend on the selected ability, catalog
-- page, a historical ID, or a key assignment to identify the current skill.
local function sweepingStrike(c,clock,player,castStatus)
    local sample = {status="unavailable", catalogAt=c.sampledAt, sampledAt=clock, readiness="unknown",
                    detailMalformed=false,castStatus=castStatus}
    local power = type(player)=="table" and player.power
    if finite(power) and power>=0 then sample.power=power
    elseif power~=nil then sample.detailMalformed=true end
    if castStatus~="idle" and castStatus~="active" and castStatus~="unavailable" then
        sample.detailMalformed=true
        sample.castStatus="unavailable"
    end
    local source = api.Ability and api.Ability.New
    if c.status~="observed" or #c.ids==0 or not source then return sample end
    local id, count = nil, 0
    for _,key in ipairs(c.ids) do
        if c.names[key]=="" then return sample end
        if c.names[key]=="Sweeping Strike" then id,count=key,count+1 end
    end
    if count==0 then sample.status="absent"; return sample end
    if count>1 then sample.status="ambiguous"; return sample end
    if #id>17 or not id:match("^A%x+$") then return sample end
    -- A cached name match must still belong to the same learned set.
    if c.sampledAt~=clock then
        local current = invoke(source.List)
        if type(current)~="table" then return sample end
        local total=0
        for key in pairs(current) do
            if not c.names[key] then return sample end
            total=total+1
        end
        if total~=#c.ids then return sample end
    end
    local detail = invoke(source.Detail,id)
    if detail==nil then return sample end
    if type(detail)~="table" or (detail.idNew or detail.id)~=id or detail.name~="Sweeping Strike" then
        sample.detailMalformed=true
        return sample
    end
    sample.status,sample.abilityId,sample.abilityName = "learned",id,detail.name
    for _,key in ipairs({"currentCooldownPaused","currentCooldownExpired","unusable","outOfRange",
                         "passive","autoattack","positioned"}) do
        if type(detail[key])=="boolean" then sample[key]=detail[key]
        elseif detail[key]~=nil then sample.detailMalformed=true end
    end
    for _,key in ipairs({"currentCooldownRemaining","costPower"}) do
        if finite(detail[key]) and detail[key]>=0 then sample[key]=detail[key]
        elseif detail[key]~=nil then sample.detailMalformed=true end
    end
    local affordable = sample.power and sample.costPower and sample.power>=sample.costPower
    if sample.castStatus=="active" or sample.autoattack or sample.positioned or sample.currentCooldownPaused
            or sample.unusable or sample.outOfRange or sample.passive
            or (sample.currentCooldownRemaining and sample.currentCooldownRemaining>0)
            or (sample.power and sample.costPower and not affordable) then
        sample.readiness="blocked"
    elseif not sample.detailMalformed and sample.castStatus=="idle"
            and sample.currentCooldownRemaining==0 and sample.currentCooldownExpired==true
            and sample.currentCooldownPaused==false and sample.unusable==false
            and sample.outOfRange==false and sample.passive==false and affordable then
        sample.readiness="candidate"
    end
    return sample
end
local function catalogPage(c)
    if c.status ~= "observed" then return {status=c.status, sampledAt=c.sampledAt, entries={}} end
    local count, entries = #c.ids, {}
    local pages = math.max(1, math.ceil(count/PAGE_SIZE))
    page = math.min(page, pages)
    for i = (page-1)*PAGE_SIZE+1, math.min(page*PAGE_SIZE,count) do
        local id = c.ids[i]
        entries[id] = c.names[id]
    end
    return {status="observed", count=count, page=page, pages=pages, sampledAt=c.sampledAt, entries=entries}
end
local function trialState()
    local t = model.trial
    if type(t) ~= "table" then return {status="inactive"} end
    local v = project(t,"started deadline","status reason playerId targetId abilityId abilityNewId","hit healingConfirmed eventsTruncated")
    for _, name in ipairs({"lastHit","lastHeal"}) do
        if type(t[name]) == "table" then
            v[name] = project(t[name],"clock damage heal overheal","kind caster target ability abilityNew normalizedAbilityId","matchesTarget matchesAbility")
        end
    end
    return v
end
local function sameUnits(playerId, targetId)
    if type(api.Unit.Lookup) ~= "function" then return false end
    local okP, p = pcall(api.Unit.Lookup,"player")
    local okT, t = pcall(api.Unit.Lookup,"player.target")
    return okP and okT and p == playerId and t == targetId
end
local function oldestEventId(events)
    local oldest, count = nil,0
    for id,e in pairs(events) do
        count=count+1
        if not oldest or e.sequence < events[oldest].sequence then oldest=id end
    end
    return oldest,count
end
function S.ObserveCombat(kind, info)
    if not nonce or type(info) ~= "table" then return end
    local caster, recipient = text(info.caster,128), text(info.target,128)
    if not caster or not recipient then return end
    local p = invoke(api.Unit.Lookup,"player")
    local t = invoke(api.Unit.Lookup,"player.target")
    if not text(p,128) then return end
    local outgoing = caster == p and (recipient == p or recipient == t)
    local incoming = kind == "damage" and caster == t and caster ~= p and recipient == p
        and finite(info.damage) and info.damage > 0
    if not outgoing and not incoming then return end
    local clock = invoke(api.Time.Frame)
    if not finite(clock) then return end
    local id = text(info.abilityNew,128)
    local name
    if id and api.Ability and api.Ability.New then
        local d=invoke(api.Ability.New.Detail,id)
        if type(d) == "table" then name=text(d.name,128) end
    end
    if not id and info.abilityNew == nil and info.ability and api.Ability and api.Ability.New then
        local d = invoke(api.Ability.New.Detail,info.ability)
        if type(d) == "table" then id=text(d.idNew,128) or text(d.id,128) end
    end
    if not sameUnits(p,t) then return end
    local e=project(info,"damage heal overheal","caster target ability abilityNew","crit")
    e.kind,e.clock,e.normalizedAbilityId,e.selectedTargetId = kind,clock,id,t
    e.abilityName=name
    if incoming then
        incomingSequence=incomingSequence+1
        e.sequence,lastIncoming=incomingSequence,e
    else
        eventSequence=eventSequence+1
        e.sequence,lastEvent=eventSequence,e
        if (kind == "damage" and finite(e.damage) and e.damage > 0) or
                (kind == "heal" and finite(e.heal) and e.heal > 0) then
            lastPositiveEvent=e
            if id then
                positives[id]=e
                local oldest,count=oldestEventId(positives)
                if count > 8 then positives[oldest]=nil end
            end
        end
    end
end
function S.ObserveDeath(info)
    if not nonce or type(info) ~= "table" then return end
    local target = text(info.target,128)
    if not target then return end
    local clock = invoke(api.Time.Frame)
    if not finite(clock) or clock < 0 or (lastDeath and clock < lastDeath.clock) then return end
    local e = project(info,"","caster target casterName targetName","")
    -- The documented event requires target; caster is genuinely optional for
    -- environmental, pet, or otherwise unattributed deaths.
    e.target=target
    deathSequence=deathSequence+1
    e.sequence,e.clock=deathSequence,clock
    lastDeath=e
end
local function currentEvent(e, clock, selectedId, maxAge)
    return e and e.selectedTargetId == selectedId and clock >= e.clock and clock-e.clock <= maxAge
end
local function writeFrame(frame)
    local wire = PREFIX .. private.AbilityReference.EncodeJson(frame) .. SUFFIX
    if #wire > MAX_BYTES and frame.combatLatch.precedingDamage then
        frame.combatLatch.precedingDamage=nil
        wire = PREFIX .. private.AbilityReference.EncodeJson(frame) .. SUFFIX
    end
    if #wire > MAX_BYTES and frame.sweepingStrike then
        frame.sweepingStrike=nil
        wire = PREFIX .. private.AbilityReference.EncodeJson(frame) .. SUFFIX
    end
    if #wire > MAX_BYTES and frame.catalog.entries and next(frame.catalog.entries) then
        frame.catalog = {status="unavailable",reason="frame-size-budget",entries={}}
        wire = PREFIX .. private.AbilityReference.EncodeJson(frame) .. SUFFIX
    end
    while #wire > MAX_BYTES and frame.positiveEvents and next(frame.positiveEvents) do
        frame.positiveEvents[oldestEventId(frame.positiveEvents)]=nil
        wire=PREFIX .. private.AbilityReference.EncodeJson(frame) .. SUFFIX
    end
    if #wire > MAX_BYTES then
        frame.status, frame.reason = "unavailable", "frame-too-large"
        frame.player, frame.target, frame.ability, frame.cast = {}, {}, {}, {status="unavailable"}
        frame.catalog, frame.controls, frame.trial, frame.readiness = {status="unavailable",entries={}}, {}, {}, {status="blocked",reason=frame.reason}
        wire = PREFIX .. private.AbilityReference.EncodeJson(frame) .. SUFFIX
    end
    bytes[(sequence-1)%8+1] = wire
    RiftReader2SurvivalWire = wire
end
function S.Publish(r)
    if not nonce then return end
    if type(r) ~= "table" or not finite(r.clock) or r.clock < 0 then uncertain(); return end
    if lastClock and r.clock < lastClock then clear(); return end
    observePlayer(r)
    if nextPublish and r.clock < nextPublish then return end
    lastClock, nextPublish, sequence = r.clock, r.clock+.2, sequence+1
    local p, t = text(r.playerId,128), text(r.targetId,128)
    local frame = {schemaVersion=1, addon="RiftReader2Casting", addonVersion=info.toc.Version, source="rift-api",
        sessionId=nonce, epoch=epoch, sequence=sequence, frameTime=r.clock,eventScope="selected-or-self/1",
        positiveEventScope="last-effective-damage-or-heal/1",positiveEventsScope="per-ability/1",
        deathScope="exact-unit-death/1",
        status="unavailable", reason="player-or-target-changed-or-unavailable",
        player={}, target={}, ability={}, cast={status="unavailable"}, catalog={status="unavailable",entries={}},
        controls={}, trial={}, readiness={status="blocked",reason="unavailable"}}
    -- Repeat both IDs around catalog/control collection. Player detail failure
    -- must not turn a cached catalog or previous target into current data.
    if p and r.reason ~= "player-unavailable" and r.reason ~= "identity-changed"
            and sameUnits(p,t) then
        local c = catalog(r.clock,p)
        local sweep = sweepingStrike(c,r.clock,r.player,r.castStatus)
        local buttons = controls(p,t)
        if sameUnits(p,t) then
            frame.sweepingStrike = sweep
            frame.status, frame.reason, frame.playerId, frame.targetId = "observed", nil, p, t
            local nums = "level health healthMax power mana energy charge spirit planar combo coordX coordY coordZ"
            frame.player = project(r.player,nums,"id name calling relation","combat dead player")
            frame.target = project(r.target,nums,"id name calling relation","combat dead player")
            frame.ability = project(r.ability,"costPower costMana costEnergy costCharge costSpirit costPlanarCharge rangeMin rangeMax castingTime cooldown currentCooldownRemaining currentCooldownDuration currentCooldownBegin",
                "id idNew name target","channeled unusable outOfRange passive autoattack positioned currentCooldownPaused currentCooldownExpired")
            frame.ability.lookupId = text(r.abilityId,128)
            if type(r.ability) == "table" and finite(r.ability.channeled) then
                frame.ability.channeled = r.ability.channeled
            end
            frame.cast = project(r.cast,"begin duration remaining","ability abilityName","expired channeled")
            frame.cast.status = r.castStatus
            frame.readiness = {status=r.status, reason=r.reason, facingAndLineOfSight="unverified"}
            frame.catalog, frame.controls, frame.trial = catalogPage(c), buttons, trialState()
            if currentEvent(lastEvent,r.clock,t,EVENT_MAX_AGE) and lastEvent.caster == p and
                    (lastEvent.target == t or lastEvent.target == p) then frame.lastEvent=lastEvent end
            if currentEvent(lastPositiveEvent,r.clock,t,POSITIVE_MAX_AGE) and lastPositiveEvent.caster == p and
                    (lastPositiveEvent.target == t or lastPositiveEvent.target == p) then frame.lastPositiveEvent=lastPositiveEvent end
            frame.positiveEvents={}
            for id,e in pairs(positives) do
                if currentEvent(e,r.clock,t,POSITIVE_MAX_AGE) and e.caster == p and
                        (e.target == t or e.target == p) then frame.positiveEvents[id]=e end
            end
            if currentEvent(lastIncoming,r.clock,t,EVENT_MAX_AGE) and lastIncoming.caster == t and
                    lastIncoming.target == p then frame.lastIncoming=lastIncoming end
            if lastDeath and r.clock >= lastDeath.clock and r.clock-lastDeath.clock <= DEATH_MAX_AGE then
                frame.lastDeath=lastDeath
            end
            if c.status == "observed" then
                local names, complete = {}, true
                for _,id in ipairs(c.ids) do
                    local name = c.names[id]
                    if name == "" then complete = false end
                    names[name] = (names[name] or 0)+1
                end
                local function identify(button)
                    if button and button.mapped then
                        button.uniqueLearnedName = complete and names[button.abilityName] == 1 and
                            c.names[button.abilityId] == button.abilityName
                    end
                end
                identify(buttons.cast)
                for _, button in pairs(buttons.actions or {}) do identify(button) end
            end
        end
    end
    if frame.status~="observed" then uncertain() end
    frame.combatLatch = latch
    writeFrame(frame)
    publishedAttacks = latch.attackSequence
    latch.precedingDamage=nil
end

local function resetSetup()
    clear()
    local clean=true
    for i=1,8 do if not invoke(prepareSlot,i,"clear") then clean=false end end
    setupCleanupPending=not clean
    return clean
end
local function setup(arg)
    local requested,list=arg:match("^%s*setup%s+([0-9a-f]+)%s+(%S+)%s*$")
    local ids,seen={},{}
    local a=api.Ability and api.Ability.New
    local learned=a and invoke(a.List)
    local valid=requested and #requested==32 and type(learned)=="table"
    if valid then
        for id in (list..","):gmatch("([^,]*),") do
            if not text(id,128) or not id:match("^A[%da-fA-F]+$") or seen[id] or not learned[id] or #ids==8 then
                valid=false; break
            end
            ids[#ids+1]=id; seen[id]=true
        end
    end
    if not invoke(canSetup) then
        clear(); setupCleanupPending=true
        return false,"out-of-combat setup unavailable; unbound, repeat setup when available"
    end
    local clean=resetSetup()
    if not valid or #ids==0 or not clean then return false,"setup refused; unbound" end
    for i,id in ipairs(ids) do
        if not invoke(prepareSlot,i,id) then
            resetSetup()
            return false,"slot "..i.." setup failed; unbound"
        end
    end
    bindSession(requested)
    return true,"bound "..nonce.." epoch="..epoch.." slots="..#ids
end
function S.Command(arg)
    if type(arg) ~= "string" or #arg > 1120 then return false,"invalid command" end
    if arg:match("^%s*setup%f[%W]") or arg:match("^%s*setup%s*$") then return setup(arg) end
    if #arg > 180 then return false,"invalid command" end
    local slot, ability = string.match(arg, "^%s*slot%s+([1-8])%s+(%S+)%s*$")
    if slot and nonce and text(ability,128) then
        if invoke(prepareSlot,tonumber(slot),ability) then
            nextPublish,cache=nil,nil
            return true,"configured slot "..slot
        end
        return false,"slot configuration unavailable"
    end
    local verb, value = string.match(arg or "", "^%s*(%w+)%s*(%S*)%s*$")
    if verb == "bind" and #value == 32 and not string.find(value,"[^0-9a-f]") then
        if setupCleanupPending then return false,"repeat setup out of combat to clear previous slots" end
        if nonce ~= value then clear(); bindSession(value) end
        return true,"bound "..nonce.." epoch="..epoch
    elseif verb == "clear" and value == "" then clear(); return true,"cleared"
    elseif verb == "status" and value == "" then
        return true,"session="..(nonce or "unbound").." epoch="..epoch.." sequence="..sequence
    elseif verb == "page" and nonce and string.match(value,"^%d+$") and cache and cache.status == "observed" then
        local n = tonumber(value)
        if n >= 1 and n <= math.max(1,math.ceil(#cache.ids/PAGE_SIZE)) then
            page=n; nextPublish=nil; return true,"catalog page "..n
        end
    elseif verb == "select" and nonce and text(value,128) then
        local a = api.Ability and api.Ability.New
        local list = a and invoke(a.List)
        if type(list) == "table" and list[value] and selectAbility(value) then
            nextPublish=nil; return true,"selected "..value
        end
        return false,"ability selection unavailable"
    end
    return false,"use /rr2surv setup NONCE ID1[,ID2...], bind NONCE, status, page N, select ID, slot 1..8 ID|clear, or clear"
end
function S.Start(inspect, casting, select, rects, slots, setupAllowed)
    api, model, selectAbility, controls, prepareSlot, canSetup = inspect, casting, select, rects, slots, setupAllowed
    attachPlayerEvents()
    local list = Command.Slash.Register("rr2surv")
    table.insert(list, {function(a,b)
        local arg = type(b) == "string" and b or type(a) == "string" and a or ""
        local _, message = S.Command(arg)
        Command.Console.Display("general",false,"RR2 survival: "..message,false)
    end,"RiftReader2Casting","Survival telemetry and ability selection"})
end
