#include "cy/loyalty.h"
#include "lua.h"
#include "lauxlib.h"
#include "lualib.h"
#include "retail_book.h"

static lua_State *desk_open(void)
{
    lua_State *vm = luaL_newstate();
    if (!vm)
        return NULL;
    lua_pushcfunction(vm, luaopen_math);
    lua_pushliteral(vm, LUA_MATHLIBNAME);
    lua_call(vm, 1, 0);

    if (luaL_loadbuffer(vm, cy_offer_code, sizeof cy_offer_code - 1, "membership") ||
        lua_pcall(vm, 0, 0, 0)) {
        lua_close(vm);
        return NULL;
    }
    return vm;
}

static void put(lua_State *vm, const char *name, int64_t value)
{
    lua_pushnumber(vm, (lua_Number)value);
    lua_setfield(vm, -2, name);
}

static int64_t read_number(lua_State *vm, const char *name)
{
    lua_getfield(vm, -1, name);
    int64_t value = (int64_t)lua_tonumber(vm, -1);
    lua_pop(vm, 1);
    return value;
}

cy_status cy_retail_grade(int32_t tier, cy_grade *out)
{
    lua_State *vm = desk_open();
    if (!vm)
        return CY_INCOMPLETE;
    lua_getglobal(vm, "grade_table");
    lua_rawgeti(vm, -1, tier);
    if (!lua_istable(vm, -1)) {
        lua_close(vm);
        return CY_NOT_FOUND;
    }
    out->tier = tier;
    out->rate = (int32_t)read_number(vm, "discount");
    out->earn_bp = (int32_t)read_number(vm, "earning_bp");
    out->welcome = (int32_t)read_number(vm, "welcome_points");
    out->months = (int32_t)read_number(vm, "valid_months");
    out->carry_cap = (int32_t)read_number(vm, "carry_cap");
    lua_close(vm);
    return CY_OK;
}

cy_status cy_retail_offer(const cy_member_request *request, cy_member_reduction *result)
{
    if (request->gross < 0 || request->gross > 999999999999LL ||
        request->rate_bp < 0 || request->rate_bp > CY_BASIS ||
        request->member_bp > CY_BASIS || request->points < 0 || request->earn_unit <= 0)
        return CY_BAD_ENTRY;
    lua_State *vm = desk_open();
    if (!vm)
        return CY_INCOMPLETE;
    lua_getglobal(vm, "till_offer");
    lua_createtable(vm, 0, 10);
    put(vm, "gross", request->gross);
    put(vm, "tier", request->tier);
    put(vm, "rate_bp", request->rate_bp);
    put(vm, "threshold", request->threshold);
    put(vm, "fixed", request->fixed);
    put(vm, "cap", request->cap);
    put(vm, "points", request->points);
    put(vm, "point_value", request->point_value);
    put(vm, "earn_unit", request->earn_unit);
    put(vm, "member_bp", request->member_bp);

    if (lua_pcall(vm, 1, 1, 0) || !lua_istable(vm, -1)) {
        lua_close(vm);
        return CY_INCONSISTENT;
    }
    result->gross = read_number(vm, "gross");
    result->member_discount = read_number(vm, "member_discount");
    result->campaign_discount = read_number(vm, "campaign_discount");
    result->points_used = read_number(vm, "points_used");
    result->points_amount = read_number(vm, "points_amount");
    result->discount = read_number(vm, "discount");
    result->net = read_number(vm, "net");
    result->earned = read_number(vm, "earned");
    result->eligible = (int32_t)read_number(vm, "eligible");
    lua_close(vm);
    return CY_OK;
}
