from teave import group_names


def test_estonian_multiword_inflection_uses_only_witnessed_name():
    groups={row.canonical:row for row in group_names(
        ["Riigi Teataja","Riigi Teatajas","Linna Teataja","Vana Teatajas"],"et")}
    assert groups["Riigi Teataja"].count==2
    assert groups["Linna Teataja"].count==1
    assert groups["Vana Teatajas"].count==1


FINNISH_FORMS=(
    "Jussi Juholaisen","Jussi Juholainen","Jussi","Juholaiselle",
    "Jussi Juholaisella","Jussi Juholaisenkin","Jussi Juholaisesta","Jussikin",
)


def test_finnish_cases_find_a_witnessed_nominative():
    group,=group_names(FINNISH_FORMS,"fi",attach_short=True)
    assert group.canonical=="Jussi Juholainen"
    assert group.count==len(FINNISH_FORMS)


def test_short_names_stay_separate_by_default_and_when_ambiguous():
    names=("Jussi Juholainen","Jussi Virtanen","Jussi")
    assert len(group_names(names,"fi",attach_short=True))==3
    assert len(group_names(names[::2],"fi"))==2
    assert group_names(["Владимир Путин","ВЛАДИМИР ПУТИН"],"ru")[0].count==2
