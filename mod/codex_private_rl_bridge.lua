-- Private-match research bridge. No campaign execution, arbitrary eval, or network access.
-- Runtime root is filled by build_mod.py. Commands use a small fixed text protocol.
local ROOT = "__RUNTIME_ROOT__/"
if not bm or bm:is_from_campaign() then return end
local function read(name)
    local f = io.open(ROOT .. name, "r")
    if not f then return nil end
    local s = f:read("*a"); f:close(); return s
end
local mode = (read("enabled.txt") or ""):match("%S+")
if mode ~= "observe" and mode ~= "train" and mode ~= "play" then return end
-- Replays are read-only demonstrations; never send them control commands.
if bm:is_replay() and mode ~= "observe" then return end
if mode == "train" and bm:is_multiplayer() then return end

local function log(s)
    local f = io.open(ROOT .. "bridge.log", "a")
    if f then f:write(os.date("%Y-%m-%d %H:%M:%S ") .. tostring(s) .. "\n"); f:close() end
end
local function safe(object, method, ...)
    local args = {...}
    local ok, value = pcall(function() return object[method](object, unpack(args)) end)
    if ok then return value end
    return nil
end
local function quote(s)
    return '"' .. tostring(s):gsub('[%z\1-\31\\"]', function(c)
        if c == '"' then return '\\"' end
        if c == '\\' then return '\\\\' end
        return string.format('\\u%04x', string.byte(c))
    end) .. '"'
end
local function json(value)
    local t = type(value)
    if value == nil then return "null" end
    if t == "boolean" then return value and "true" or "false" end
    if t == "number" then
        if value ~= value or value > 1e30 or value < -1e30 then return "null" end
        return tostring(value)
    end
    if t == "string" then return quote(value) end
    if t ~= "table" then return quote(tostring(value)) end
    local parts = {}
    if value.__array then
        for i = 1, #value do parts[#parts+1] = json(value[i]) end
        return "[" .. table.concat(parts, ",") .. "]"
    end
    for k,v in pairs(value) do parts[#parts+1] = quote(k) .. ":" .. json(v) end
    return "{" .. table.concat(parts, ",") .. "}"
end
local session = tostring(os.time()) .. "_" .. tostring({}):gsub("%W", "")
local last_seq, pending, state_seq, last_error = 0, nil, 0, nil
local units, controllers = {}, {}
local recorded_ms, recorded_phase = -100000, nil
local player_alliance, player_army = bm:local_alliance(), bm:local_army()
local battle_context = common.get_context_value("BattleRoot")
local function vector(p)
    return {x=p:get_x(), y=p:get_y(), z=p:get_z()}
end
local function snapshot()
    local list = {__array=true}
    units = {}
    local alliances = bm:alliances()
    for a=1,alliances:count() do
        local armies = alliances:item(a):armies()
        for b=1,armies:count() do
            local army = armies:item(b)
            local group = army:units()
            for i=1,group:count() do
                local u = group:item(i)
                local id = tostring(u:unique_ui_id())
                units[id] = {unit=u, army=army, own=a==player_alliance and b==player_army}
                local pos = vector(u:position())
                list[#list+1] = {
                    id=id, alliance=a, army=b, own=units[id].own,
                    key=u:type(), x=pos.x, z=pos.z, hp=u:unary_hitpoints(),
                    men=u:number_of_men_alive(), initial_men=u:initial_number_of_men(),
                    routing=u:is_routing(), shattered=u:is_shattered(),
                    deployed=safe(u,"is_deployed"), controllable=safe(u,"is_controllable"),
                    melee=u:is_in_melee(), moving=u:is_moving(),
                    ammo=safe(u,"ammo_left"), starting_ammo=safe(u,"starting_ammo"),
                    range=safe(u,"missile_range"), speed=u:fast_speed(),
                    cavalry=u:is_cavalry(), artillery=u:is_artillery(),
                    flying=u:is_currently_flying(), bearing=u:bearing(),
                    ordered_bearing=safe(u,"ordered_bearing"), ordered_width=safe(u,"ordered_width"),
                    idle=safe(u,"is_idle"), moving_fast=safe(u,"is_moving_fast"),
                    under_fire=safe(u,"is_under_missile_attack"),
                    target=safe(u,"current_target") and tostring(safe(safe(u,"current_target"),"unique_ui_id")) or nil,
                    visible=safe(u,"is_visible_to_alliance",alliances:item(player_alliance)),
                    ordered_x=vector(u:ordered_position()).x, ordered_z=vector(u:ordered_position()).z
                }
            end
        end
    end
    local points = {__array=true}
    local manager = bm:capture_location_manager()
    for i=1,manager:count() do
        local point = manager:item(i)
        local pos = vector(point:position())
        points[#points+1] = {id=point:unique_id(), key=point:script_id(), type=point:type(),
            x=pos.x, z=pos.z, owner=point:holding_alliance_id(),
            enabled=point:is_enabled(), locked=point:is_locked(),
            contested=point:is_contested(), victory=point:contributes_to_victory()}
    end
    state_seq = state_seq + 1
    return {protocol=1, session=session, seq=state_seq, ack=last_seq,
        pending=pending, error=last_error, mode=mode, unix_time=os.time(),
        time_ms=bm:time_elapsed_ms(), phase=bm:get_current_phase_name(),
        battle_type=bm:battle_type(), battle_name=safe(battle_context,"Call","BattleNameText"),
        multiplayer=bm:is_multiplayer(), replay=bm:is_replay(),
        player_alliance=player_alliance, player_army=player_army,
        terminal=bm:battle_outcome_decided(), winner=bm:victorious_alliance(),
        remaining_time=bm:remaining_conflict_time(), units=list, points=points}
end
local function publish()
    local ok, state = pcall(snapshot)
    if not ok then log("snapshot: " .. tostring(state)); return end
    local encoded, payload = pcall(json, state)
    if not encoded then log("encode: " .. tostring(payload)); return end
    local f, err = io.open(ROOT .. "state.json", "w")
    if not f then log("state write: " .. tostring(err)); return end
    local wrote, write_err = pcall(function() f:write(payload); f:close() end)
    if not wrote then log("write: " .. tostring(write_err)); pcall(function() f:close() end) end
    -- Record in game time so playback acceleration does not skip observations.
    -- This branch only observes replay execution; it never issues unit orders.
    if mode=="observe" and state.replay and (state.time_ms-recorded_ms>=500 or state.phase~=recorded_phase) then
        local capture = io.open(ROOT .. "replay_" .. session .. ".jsonl", "a")
        if capture then
            capture:write(payload .. "\n"); capture:close()
            recorded_ms=state.time_ms; recorded_phase=state.phase
        end
    end
end
local function controller(id)
    local entry = units[id]
    if not entry or not entry.own then error("not a local unit: " .. tostring(id)) end
    if not controllers[id] then
        local uc = entry.army:create_unit_controller()
        uc:add_units(entry.unit); controllers[id] = uc
    end
    return controllers[id], entry.unit
end
local function finite(s)
    local x = tonumber(s)
    if not x or x~=x or math.abs(x)>10000 then error("invalid coordinate") end
    return x
end
local function orders(lines)
    for _,line in ipairs(lines) do
        local op,id,arg1,arg2 = line:match("^(%S+)%s+(%S+)%s*(%S*)%s*(%S*)$")
        if op then
            local uc,u = controller(id)
            if u:number_of_men_alive()>0 and not u:is_shattered() and not u:is_routing() then
                if op=="MOVE" then uc:goto_location(v(finite(arg1), finite(arg2)), true)
                elseif op=="ATTACK" then
                    local target = units[arg1]
                    if not target or target.unit:alliance_index()==player_alliance then error("invalid enemy") end
                    uc:attack_unit(target.unit, true, true)
                elseif op=="HALT" then uc:halt()
                elseif op=="RELEASE" then uc:release_control(); controllers[id]=nil
                else error("unsupported order: " .. op) end
            end
        elseif line~="" then error("malformed order") end
    end
end
local function finish()
    if not pending then return end
    if mode=="train" then bm:modify_battle_speed(0) end
    last_seq = pending; pending=nil; publish()
end
local function handle(body)
    local lines = {}
    for line in body:gmatch("[^\r\n]+") do lines[#lines+1]=line end
    local sid,seq,op,dt,speed = (lines[1] or ""):match("^(%S+)%s+(%d+)%s+(%S+)%s*(%S*)%s*(%S*)$")
    seq = tonumber(seq)
    if sid~=session or not seq or seq<=last_seq or pending then return end
    table.remove(lines,1)
    if mode=="observe" then return end
    last_error=nil
    if op=="start" and mode=="train" then
        last_seq=seq
        if bm:get_current_phase_name()=="Deployment" then bm:end_current_battle_phase() end
    elseif op=="reset" and mode=="train" then
        last_seq=seq; publish(); log("reset " .. session)
        local restart_context = cco("CcoBattleRoot", "")
        if not restart_context then error("battle context is unavailable") end
        log("restart context conquest=" .. tostring(restart_context:Call("IsConquest")))
        bm:modify_battle_speed(1)
        restart_context:Call("RestartBattle")
        return
    elseif op=="release" then
        for _,uc in pairs(controllers) do uc:release_control() end
        controllers={}
        if mode=="train" then bm:modify_battle_speed(1) end
        last_seq=seq
    elseif op=="step" and mode=="train" then
        dt, speed = tonumber(dt), tonumber(speed)
        if not dt or dt<100 or dt>30000 or not speed or speed<0.1 or speed>10 then error("invalid step timing") end
        -- A final engine tick can resolve the battle after the previous paused
        -- observation. Acknowledge that terminal state without issuing orders.
        if bm:battle_outcome_decided() then last_seq=seq; publish(); return end
        if bm:get_current_phase_name()~="Deployed" then error("battle is not active") end
        orders(lines)
        pending=seq
        bm:callback(finish,dt,"codex_rl_step")
        bm:modify_battle_speed(speed)
    elseif op=="act" and mode=="play" then orders(lines); last_seq=seq
    else error("unsupported operation in mode " .. tostring(mode)) end
    publish()
end
local function poll()
    local body = read("command.txt")
    if body then
        local ok,err = pcall(handle,body)
        if not ok then
            last_error=tostring(err)
            local seq=tonumber(body:match("^%S+%s+(%d+)"))
            if seq then last_seq=seq end
            pending=nil
            if mode=="train" then bm:modify_battle_speed(0) end
            log("command: " .. last_error)
        end
    end
    publish()
end
bm:register_phase_change_callback("Deployed",function()
    if mode=="train" then bm:modify_battle_speed(0) end
    publish()
end)
bm:register_phase_change_callback("VictoryCountdown",function() finish(); publish() end)
bm:register_phase_change_callback("Complete",publish)
bm:repeat_real_callback(poll,250,"codex_rl_poll")
if mode=="observe" and bm:is_replay() then
    bm:repeat_callback(publish,500,"codex_rl_replay_record")
    for _,event_name in ipairs({"Move","Move Orientation Width","Move Rotation Angle","Attack Unit","Halt"}) do
        bm:register_command_handler_callback(event_name,function(event)
            local target = safe(event,"get_unit")
            local row = {time_ms=bm:time_elapsed_ms(), name=event_name,
                target=target and tostring(safe(target,"unique_ui_id")) or nil}
            local f=io.open(ROOT .. "events_" .. session .. ".jsonl","a")
            if f then f:write(json(row) .. "\n"); f:close() end
        end,"codex_rl_observe_" .. event_name)
    end
end
log("loaded " .. session .. " mode=" .. mode)
publish()
