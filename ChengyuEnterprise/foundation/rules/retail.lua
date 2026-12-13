local function split(amount, rate)
    return math.floor((amount * rate + 5000) / 10000)
end

local function rate_for(tier, manual)
    if manual >= 0 then
        return manual
    end
    local grade = grade_table[tier]
    if grade then
        return grade.discount
    end
    return 0
end

local function award(eligible_amount, options)
    if eligible_amount < options.threshold then
        return 0, false
    end
    local benefit
    if options.fixed > 0 then
        benefit = options.fixed
    else
        benefit = split(eligible_amount, options.rate_bp)
    end

    if options.cap > 0 then
        benefit = math.min(benefit, options.cap)
    end
    return math.min(eligible_amount, benefit), true
end

local function apply_points(available, requested, rate)
    if requested == 0 or rate <= 0 then
        return 0, 0
    end
    local used = math.min(requested, math.floor(available / rate))
    return used, used * rate
end

function till_offer(options)
    local gross = options.gross
    local member_bp = rate_for(options.tier, options.member_bp)
    local member = split(gross, member_bp)
    local adjusted = gross - member
    local campaign, eligible = award(adjusted, options)
    local remainder = adjusted - campaign
    local points, credit = apply_points(remainder, options.points, options.point_value)
    local net = remainder - credit

    return {
        gross = gross,
        member_discount = member,
        campaign_discount = campaign,
        points_used = points,
        points_amount = credit,
        discount = gross - net,
        net = net,
        earned = math.floor(net / options.earn_unit),
        eligible = eligible and 1 or 0
    }
end
