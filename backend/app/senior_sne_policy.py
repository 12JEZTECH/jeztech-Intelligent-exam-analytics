"""Additive senior admission and SNE policy helpers. Draft local policy, not certified national rules."""
LEVELS=[("PP1","PRE_PRIMARY"),("PP2","PRE_PRIMARY")]+[(f"G{i}","LOWER_PRIMARY" if i<=3 else "UPPER_PRIMARY" if i<=6 else "JUNIOR_SCHOOL" if i<=9 else "SENIOR_SCHOOL") for i in range(1,13)]+[(f"F{i}","SECONDARY_844") for i in range(1,5)]+[("SNE_"+s,"SNE_STAGE_BASED") for s in ("FOUNDATION","INTERMEDIATE","PREVOC","VOCATIONAL")]
def validate(pathway,math,electives,required="EITHER"):
    errors=[]
    if pathway not in ("STEM","SOCIAL_SCIENCES","ARTS_SPORTS"): errors.append("Invalid pathway")
    if math not in ("CORE_MATH","ESSENTIAL_MATH"): errors.append("Select one mathematics subject")
    if required not in ("EITHER",math): errors.append("Mathematics does not match combination")
    if len(electives)!=3 or len(set(electives))!=3: errors.append("Three distinct electives required")
    if set(electives)&{"ENG","KISW","KSL","CORE_MATH","ESSENTIAL_MATH","CSL"}: errors.append("Core subjects cannot be electives")
    pure=len(set(electives)&{"BIO","CHEM","PHY"})
    if (pathway=="STEM" or pure>=2) and math!="CORE_MATH": errors.append("Core Mathematics required")
    if pure and "GEN_SCI" in electives: errors.append("General Science excludes pure sciences")
    if len(set(electives)&{"CRE","IRE","HRE"})>1: errors.append("Only one religious education subject")
    return errors
def entry_config(band):
    mode={"PRE_PRIMARY":"RUBRIC_AND_SUBSTRAND","LOWER_PRIMARY":"RUBRIC_AND_SUBSTRAND","UPPER_PRIMARY":"SCORE_AND_RUBRIC_8_TIER","JUNIOR_SCHOOL":"SCORE_AND_RUBRIC_8_TIER","SENIOR_SCHOOL":"SCORE_AND_RUBRIC_8_TIER","SNE_STAGE_BASED":"SNE_SUPPORT_LEVEL_1_TO_4","SECONDARY_844":"NUMERIC_844_12_POINT"}[band]
    return dict(input_mode=mode,show_class_rank=band=="SECONDARY_844",requires_elective_filter=band=="SENIOR_SCHOOL")
SUPPORT={4:"Independent",3:"Prompted",2:"Guided",1:"Hand-over-hand"}
