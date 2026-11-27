LogTo("projects/kou-21-137-cyclic-wreath-powers-20260730/analysis_reports/mann2005_power_closed_check.txt");

IsRawSquareClosed := function(group)
    local values, left, right;
    values := Set(Elements(group), element -> element^2);
    for left in values do
        for right in values do
            if not left * right in values then
                return rec(
                    closed := false,
                    value_count := Length(values),
                    left := left,
                    right := right,
                    product := left * right
                );
            fi;
        od;
    od;
    return rec(closed := true, value_count := Length(values));
end;

FindSectionWitness := function(group)
    local subgroup_class, subgroup, normal, section, result;
    for subgroup_class in ConjugacyClassesSubgroups(group) do
        subgroup := Representative(subgroup_class);
        for normal in NormalSubgroups(subgroup) do
            section := FactorGroup(subgroup, normal);
            result := IsRawSquareClosed(section);
            if not result.closed then
                return rec(
                    found := true,
                    subgroup_order := Size(subgroup),
                    subgroup_id := IdGroup(subgroup),
                    normal_order := Size(normal),
                    section_order := Size(section),
                    section_id := IdGroup(section),
                    square_value_count := result.value_count,
                    left := result.left,
                    right := result.right,
                    product := result.product
                );
            fi;
        od;
    od;
    return rec(found := false);
end;

Print("SCOPE|definition=every_section_has_multiplicatively_closed_raw_square_values");
Print("|groups=[128,928..937]\n");

for identifier in [928 .. 937] do
    group := SmallGroup(128, identifier);
    own_result := IsRawSquareClosed(group);
    witness := FindSectionWitness(group);
    Print(
        "GROUP|id=[128,", identifier, "]",
        "|class=", NilpotencyClassOfGroup(group),
        "|derived_order=", Size(DerivedSubgroup(group)),
        "|center_order=", Size(Centre(group)),
        "|own_square_closed=", own_result.closed,
        "|mann_power_closed=", not witness.found
    );
    if witness.found then
        Print(
            "|witness_subgroup_order=", witness.subgroup_order,
            "|witness_subgroup_id=", witness.subgroup_id,
            "|witness_normal_order=", witness.normal_order,
            "|witness_section_order=", witness.section_order,
            "|witness_section_id=", witness.section_id,
            "|witness_square_value_count=", witness.square_value_count,
            "|witness_left=", witness.left,
            "|witness_right=", witness.right,
            "|witness_product=", witness.product
        );
    fi;
    Print("\n");
od;

Print("DONE\n");
LogTo();
QUIT;
