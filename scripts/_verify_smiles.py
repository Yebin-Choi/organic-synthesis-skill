import json, sys
from rdkit import Chem
from rdkit.Chem import Descriptors, rdMolDescriptors
CAND = [
 ("celecoxib","celecoxib","CC1=CC=C(C=C1)c1cc(nn1c1ccc(cc1)S(N)(=O)=O)C(F)(F)F",381.37,"C17H14F3N3O2S"),
 ("imatinib","imatinib","CN1CCN(Cc2ccc(cc2)C(=O)Nc2ccc(C)c(Nc3nccc(n3)-c3cccnc3)c2)CC1",493.60,"C29H31N7O"),
 ("lapatinib","lapatinib","CS(=O)(=O)CCNCc1ccc(o1)-c1ccc2ncnc(Nc3ccc(OCc4cccc(F)c4)c(Cl)c3)c2c1",581.06,"C29H26ClFN4O4S"),
 ("valsartan","valsartan","CCCCC(=O)N(Cc1ccc(cc1)-c1ccccc1-c1nn[nH]n1)C(C(C)C)C(=O)O",435.52,"C24H29N5O3"),
 ("acetaminophen","acetaminophen","CC(=O)Nc1ccc(O)cc1",151.16,"C8H9NO2"),
]
out=[]; bad=0
for key,ko,smi,mw_ref,formula_ref in CAND:
    m=Chem.MolFromSmiles(smi)
    if m is None:
        print(f"PARSE FAIL {key}"); bad+=1; continue
    mw=Descriptors.MolWt(m); formula=rdMolDescriptors.CalcMolFormula(m)
    f_ok = formula.rstrip('+-')==formula_ref
    mw_ok = abs(mw-mw_ref)<0.6
    flag = "OK " if (f_ok and mw_ok) else "MISMATCH"
    if not (f_ok and mw_ok): bad+=1
    print(f"{flag} {key:14s} MW {mw:7.2f} (ref {mw_ref:7.2f})  {formula:18s} (ref {formula_ref})")
    out.append({"key":key,"name_ko":ko,"smiles":Chem.MolToSmiles(m),
                "mw":round(mw,2),"formula":formula,
                "heavy_atoms":m.GetNumHeavyAtoms(),
                "rings":rdMolDescriptors.CalcNumRings(m),
                "rotatable":rdMolDescriptors.CalcNumRotatableBonds(m),
                "tpsa":round(rdMolDescriptors.CalcTPSA(m),2)})
json.dump(out, open(sys.argv[1],"w",encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"\nwrote {sys.argv[1]} | mismatches={bad}")
