TYPE typRecipe :
STRUCT
      name : STRING(8);
      uNom : Real;     // nominal supply voltage in V
      iMin : Real;     // lowest allowed current in A
      iMax : Real;     // highest allowed current in A
      luxMin : Real;   // lowest allowed brightness in lx
   END_STRUCT
END_TYPE
