"""Illustrative monitoring locations, NOT an official hazard-zone inventory.
Coordinates are approximate town/corridor reference points. Replace with surveyed sites."""
ZONES = [
 ("nh10-sikkim","NH-10 / Gangtok corridor","Sikkim",27.33,88.61,"Himalayan road corridor"),
 ("mangan","Mangan / Teesta valley","Sikkim",27.51,88.53,"Glacial valley / river cuts"),
 ("darjeeling","Darjeeling town slopes","West Bengal",27.04,88.26,"Urban hill slopes"),
 ("kalimpong","Kalimpong ridge","West Bengal",27.06,88.47,"Ridge settlement"),
 ("kohima","Kohima hill road","Nagaland",25.67,94.11,"Hill road"),
 ("dimapur","Dimapur–Kohima approach","Nagaland",25.91,93.73,"Foothill corridor"),
 ("aizawl","Aizawl ridge settlement","Mizoram",23.73,92.72,"Urban ridge"),
 ("lunglei","Lunglei hill slopes","Mizoram",22.88,92.73,"Hill settlement"),
 ("shillong","Shillong / Umiam slope","Meghalaya",25.57,91.88,"Plateau road cuts"),
 ("cherrapunji","Sohra / Cherrapunji","Meghalaya",25.27,91.73,"High-rainfall escarpment"),
 ("itanagar","Itanagar–Naharlagun cut","Arunachal Pradesh",27.08,93.61,"Foothill road"),
 ("tawang","Tawang approach road","Arunachal Pradesh",27.59,91.86,"High mountain road"),
 ("imphal","Imphal–Jiribam NH-37","Manipur",24.82,93.94,"Hill-road corridor"),
 ("ukhrul","Ukhrul hill slopes","Manipur",25.10,94.36,"Hill settlement"),
 ("joshimath","Joshimath / Chamoli","Uttarakhand",30.55,79.56,"Himalayan town"),
 ("rudraprayag","Rudraprayag valley","Uttarakhand",30.28,78.98,"River valley"),
 ("tehri","Tehri reservoir slopes","Uttarakhand",30.38,78.48,"Reservoir rim"),
 ("dehradun","Dehradun / Mussoorie road","Uttarakhand",30.32,78.03,"Foothill road"),
 ("shimla","Shimla town slopes","Himachal Pradesh",31.10,77.17,"Urban hill slopes"),
 ("manali","Manali / Beas valley","Himachal Pradesh",32.24,77.19,"Mountain valley"),
 ("dharamshala","Dharamshala / McLeod Ganj","Himachal Pradesh",32.22,76.32,"Dhauladhar foothills"),
 ("srinagar","Srinagar–Ramban corridor","Jammu & Kashmir",33.45,75.20,"Mountain highway"),
 ("leh","Leh valley","Ladakh",34.15,77.58,"High-altitude valley"),
 ("munnar","Munnar / Idukki","Kerala",10.09,77.06,"Western Ghats"),
 ("wayanad","Wayanad / Meppadi","Kerala",11.56,76.13,"Western Ghats"),
 ("ooty","Udhagamandalam / Nilgiris","Tamil Nadu",11.41,76.70,"Western Ghats"),
 ("kodagu","Madikeri / Kodagu","Karnataka",12.42,75.74,"Western Ghats"),
 ("chikkamagaluru","Chikkamagaluru slopes","Karnataka",13.32,75.77,"Western Ghats"),
 ("mahabaleshwar","Mahabaleshwar ghats","Maharashtra",17.92,73.66,"Western Ghats"),
 ("araku","Araku valley","Andhra Pradesh",18.33,82.87,"Eastern Ghats"),
]
def seed_zones():
    return [{"id": i, "name": n, "state": s, "lat": la, "lon": lo, "region": r,
             "inventory_status": "illustrative reference point, not surveyed hazard boundary"}
            for i,n,s,la,lo,r in ZONES]
