"""菜名中文翻译。

查找顺序：
1. DISHES：整道菜的人工译名（最准，常见菜都放这里）
2. 否则按词拼：先把 " with / over / on " 拆成「主菜 配 配菜」，再用 WORDS 逐词翻译
3. 有任何一个词不认识，就不给中文名（宁缺毋滥），并记到 meta.zh_missing 里，方便以后补

想补翻译：在 DISHES 里加一行「小写英文菜名: 中文名」即可；
英文里的连字符、撇号、标点会被忽略，所以写 "montreal spiced flank steak" 就能匹配 "Montreal-Spiced Flank Steak"。
"""
import re

DISHES = {
    # —— 牛 ——
    "beef stroganoff": "俄式酸奶油炖牛肉",
    "beef pizzaiola": "意式番茄炖牛肉",
    "lomo saltado": "秘鲁炒牛柳配薯条",
    "beef lomo saltado": "秘鲁炒牛柳配薯条",
    "chopped cheese": "纽约碎牛肉芝士堡",
    "beef chopped cheese": "纽约碎牛肉芝士堡",
    "loaded chopped cheese fries": "满料碎牛肉芝士薯条",
    "roast beef and gouda sandwich": "烤牛肉高达芝士三明治",
    "shrimp curry bowl": "咖喱虾饭",
    "ysc poke bowl spicy salmon": "香辣三文鱼波奇饭",
    "ysc poke bowl spicy tuna": "香辣金枪鱼波奇饭",
    "ysc poke bowl classic salmon": "经典三文鱼波奇饭",
    "ysc poke bowl classic tuna": "经典金枪鱼波奇饭",
    "beef barbacoa": "墨西哥慢炖牛肉",
    "beef birria melt": "墨西哥炖牛肉芝士烤三明治",
    "beef birria sandwich": "墨西哥炖牛肉三明治",
    "beef birria tacos": "墨西哥炖牛肉塔可",
    "birria tacos": "墨西哥炖牛肉塔可",
    "mojo beef": "古巴蒜香橙汁牛肉",
    "mothers beef brisket": "家常炖牛胸肉",
    "beef brisket": "牛胸肉",
    "beef machaca brisket tacos": "墨西哥手撕牛胸肉塔可",
    "braised beef brisket machaca": "墨西哥炖手撕牛胸肉",
    "espresso spice rubbed beef brisket": "咖啡香料烤牛胸肉",
    "slow cooked barbequed brisket": "慢烤烧烤牛胸肉",
    "slow cooked barbecued brisket": "慢烤烧烤牛胸肉",
    "barbecue beef brisket grinder": "烧烤牛胸肉潜艇堡",
    "beef meatball grinder": "牛肉丸潜艇堡",
    "montreal spiced flank steak": "蒙特利尔香料牛腹肉排",
    "ground beef tacos": "牛肉末塔可",
    "beef and chicken meatballs with pomodoro": "番茄酱牛肉鸡肉丸",
    "baked ziti with beef": "牛肉焗通心粉",
    "yale beef burger": "耶鲁牛肉汉堡",
    "bacon jam pub burger": "培根酱酒馆汉堡",
    "oklahoma style beef burger": "俄克拉荷马洋葱牛肉汉堡",
    "hummels nitrate free hot dog": "Hummel 无亚硝酸盐热狗",
    "stir fried sweet potato noodles japchae with bulgogi beef and vegetables": "韩式烤牛肉杂菜粉丝",
    "japchae": "韩式杂菜粉丝",
    "beef bulgogi": "韩式烤牛肉",
    "bulgogi beef": "韩式烤牛肉",
    "korean bbq beef": "韩式烤牛肉",
    "beef and broccoli": "西兰花炒牛肉",
    "mongolian beef": "蒙古牛肉",
    "beef pho": "越南牛肉粉",
    "pho": "越南河粉",
    "philly cheesesteak": "费城芝士牛肉三明治",
    "philly cheese steak": "费城芝士牛肉三明治",
    "cheesesteak": "芝士牛肉三明治",
    "beef chili": "辣味炖牛肉豆",
    "chili con carne": "辣味炖牛肉豆",
    "meatloaf": "美式烤肉饼",
    "pot roast": "炖牛肉",
    "yankee pot roast": "美式炖牛肉",
    "corned beef": "咸牛肉",
    "corned beef hash": "咸牛肉土豆碎",
    "reuben": "鲁本三明治（咸牛肉酸菜）",
    "reuben sandwich": "鲁本三明治（咸牛肉酸菜）",
    "swedish meatballs": "瑞典肉丸",
    "spaghetti and meatballs": "意面配肉丸",
    "beef lasagna": "牛肉千层面",
    "lasagna": "千层面",
    "beef bourguignon": "勃艮第红酒炖牛肉",
    "steak frites": "牛排配薯条",
    "carne asada": "墨西哥烤牛肉",
    "beef fajitas": "牛肉法士达",
    "steak fajitas": "牛排法士达",
    "braised short ribs": "炖牛小排",
    "braised short rib": "炖牛小排",
    "salisbury steak": "索尔兹伯里牛肉饼",
    "sloppy joe": "肉酱汉堡",
    "sloppy joes": "肉酱汉堡",
    "beef empanadas": "牛肉馅酥饺",
    "beef ragu": "意式肉酱",
    "bolognese": "意式肉酱",
    "cheeseburger": "芝士汉堡",
    "hamburger": "汉堡",
    "hot dog": "热狗",
    "beef tacos": "牛肉塔可",
    "beef stew": "炖牛肉",
    "picadillo": "拉美肉末",
    "ropa vieja": "古巴手撕牛肉",
    "beef rendang": "印尼仁当牛肉",
    "beef kofta": "中东牛肉丸串",
    "beef kebabs": "牛肉串",
    # —— 羊 ——
    "lamb gyro": "希腊羊肉卷",
    "gyro": "希腊烤肉卷",
    "gyros": "希腊烤肉卷",
    "lamb tagine": "摩洛哥塔吉锅炖羊肉",
    "lamb kofta": "中东羊肉丸串",
    "lamb shawarma": "羊肉沙威玛",
    "shawarma": "沙威玛",
    "shepherds pie": "牧羊人派（肉末土豆泥派）",
    "shephards pie": "牧羊人派（肉末土豆泥派）",
    "dino style shephards pie": "牧羊人派（肉末土豆泥派）",
    "cottage pie": "农舍派（牛肉末土豆泥派）",
    "lamb stew": "炖羊肉",
    "lamb curry": "咖喱羊肉",
    "lamb rogan josh": "印式红咖喱羊肉",
    "rogan josh": "印式红咖喱羊肉",
    "moussaka": "希腊茄子肉酱千层",
    "leg of lamb": "烤羊腿",
    "roast leg of lamb": "烤羊腿",
    "lamb chops": "羊排",
    "lamb burger": "羊肉汉堡",
    "lamb meatballs": "羊肉丸",
    "lamb biryani": "羊肉印度香饭",
    "goat curry": "咖喱山羊肉",
    # —— 鱼 ——
    "tuna poke bowl": "金枪鱼波奇饭",
    "salmon poke bowl": "三文鱼波奇饭",
    "classic salmon poke bowl": "经典三文鱼波奇饭",
    "yuzu salmon bowl": "柚子三文鱼饭",
    "cranberry glazed salmon with celeriac slaw": "蔓越莓烧三文鱼配根芹菜沙拉",
    "fried beer battered cod": "啤酒面糊炸鳕鱼",
    "beer battered cod": "啤酒面糊炸鳕鱼",
    "roasted cod fish": "烤鳕鱼",
    "roasted new england cod with peppers onions tomatoes": "烤新英格兰鳕鱼配彩椒洋葱番茄",
    "honey chipotle glazed salmon": "蜂蜜烟熏辣椒三文鱼",
    "teriyaki glazed salmon": "照烧三文鱼",
    "teriyaki salmon": "照烧三文鱼",
    "miso glazed salmon": "味噌三文鱼",
    "miso salmon": "味噌三文鱼",
    "berkeley white miso salmon": "伯克利白味噌三文鱼",
    "herb and honey roasted salmon": "香草蜂蜜烤三文鱼",
    "roasted salmon": "烤三文鱼",
    "scrambled eggs with smoked salmon": "烟熏三文鱼炒蛋",
    "flounder francaise": "法式蛋煎比目鱼",
    "chefs choice daily catch": "主厨精选当日鲜鱼",
    "daily catch": "当日鲜鱼",
    "crispy baja fish tacos with cilantro lime crema": "香脆下加州炸鱼塔可配香菜青柠酱",
    "baja fish tacos": "下加州炸鱼塔可",
    "fish tacos": "鱼肉塔可",
    "fish and chips": "炸鱼薯条",
    "fish sandwich": "炸鱼三明治",
    "tuna salad": "金枪鱼沙拉",
    "tuna salad sandwich": "金枪鱼沙拉三明治",
    "tuna melt": "金枪鱼芝士烤三明治",
    "salmon cakes": "三文鱼饼",
    "sushi": "寿司",
    "ceviche": "酸橘汁腌鱼",
    "blackened catfish": "香料焦烤鲶鱼",
    "fish chowder": "鱼肉浓汤",
    "salmon burger": "三文鱼汉堡",
    # —— 虾·海鲜 ——
    "shrimp and grits": "虾仁配玉米粥",
    "bang bang shrimp": "甜辣蛋黄酱炸虾",
    "shrimp singapore fried noodles": "星洲虾仁炒米粉",
    "singapore noodles": "星洲炒米粉",
    "shrimp green curry stir fry": "青咖喱炒虾",
    "cornmeal crusted shrimp po boy": "玉米粉炸虾三明治",
    "shrimp po boy": "炸虾三明治",
    "new england clam chowder": "新英格兰蛤蜊浓汤",
    "clam chowder": "蛤蜊浓汤",
    "manhattan clam chowder": "曼哈顿番茄蛤蜊汤",
    "shrimp scampi": "蒜香黄油虾",
    "shrimp fried rice": "虾仁炒饭",
    "shrimp pad thai": "泰式虾仁炒河粉",
    "pad thai": "泰式炒河粉",
    "jambalaya": "卡真什锦饭",
    "shrimp jambalaya": "卡真虾仁什锦饭",
    "paella": "西班牙海鲜饭",
    "seafood paella": "西班牙海鲜饭",
    "cioppino": "旧金山海鲜番茄汤",
    "lobster roll": "龙虾卷",
    "lobster bisque": "龙虾浓汤",
    "crab cakes": "蟹饼",
    "crab cake": "蟹饼",
    "shrimp tacos": "虾仁塔可",
    "shrimp and sausage gumbo": "秋葵虾仁香肠浓汤",
    "gumbo": "卡真秋葵浓汤",
    "fried calamari": "炸鱿鱼圈",
    "coconut shrimp": "椰丝炸虾",
    "popcorn shrimp": "炸虾球",
    "garlic shrimp": "蒜香虾",
    "mussels marinara": "番茄酱青口贝",
    "shrimp tempura": "天妇罗炸虾",
    "tempura shrimp": "天妇罗炸虾",
}

# 多词短语放前面会被优先匹配（程序会按长度自动排序）
WORDS = {
    # 鱼
    "salmon": "三文鱼", "smoked salmon": "烟熏三文鱼", "cod": "鳕鱼", "cod fish": "鳕鱼", "codfish": "鳕鱼",
    "tuna": "金枪鱼", "ahi": "金枪鱼", "ahi tuna": "金枪鱼", "tilapia": "罗非鱼", "pollock": "狭鳕",
    "haddock": "黑线鳕", "halibut": "大比目鱼", "flounder": "比目鱼", "catfish": "鲶鱼", "trout": "鳟鱼",
    "swordfish": "剑鱼", "mahi mahi": "鬼头刀鱼", "mahi": "鬼头刀鱼", "sea bass": "海鲈鱼", "bass": "鲈鱼",
    "branzino": "欧洲鲈鱼", "snapper": "鲷鱼", "red snapper": "红鲷鱼", "hake": "无须鳕", "sole": "鳎鱼",
    "barramundi": "尖吻鲈", "arctic char": "北极红点鲑", "mackerel": "鲭鱼", "sardines": "沙丁鱼",
    "anchovy": "凤尾鱼", "anchovies": "凤尾鱼", "fish": "鱼", "whitefish": "白鱼", "white fish": "白鱼",
    "bluefish": "蓝鱼", "scrod": "小鳕鱼", "daily catch": "当日鲜鱼",
    # 虾·海鲜
    "shrimp": "虾", "prawn": "大虾", "prawns": "大虾", "scallop": "扇贝", "scallops": "扇贝",
    "clam": "蛤蜊", "clams": "蛤蜊", "mussel": "青口贝", "mussels": "青口贝", "oyster": "生蚝", "oysters": "生蚝",
    "crab": "蟹", "lobster": "龙虾", "calamari": "鱿鱼", "squid": "鱿鱼", "octopus": "章鱼", "seafood": "海鲜",
    # 牛羊及其它肉
    "beef": "牛肉", "steak": "牛排", "brisket": "牛胸肉", "flank steak": "牛腹肉排", "flank": "牛腹肉",
    "skirt steak": "牛裙排", "sirloin": "西冷牛肉", "ribeye": "肉眼牛排", "rib eye": "肉眼牛排",
    "short rib": "牛小排", "short ribs": "牛小排", "ground beef": "牛肉末", "meatball": "肉丸", "meatballs": "肉丸",
    "burger": "汉堡", "burgers": "汉堡", "cheeseburger": "芝士汉堡", "patty": "肉饼", "steak tips": "牛排块",
    "roast beef": "烤牛肉", "corned beef": "咸牛肉", "pastrami": "熏牛肉", "birria": "墨西哥炖牛肉",
    "barbacoa": "墨西哥慢炖牛肉", "bulgogi": "韩式烤肉", "carne asada": "墨西哥烤牛肉",
    "lamb": "羊肉", "leg of lamb": "羊腿", "lamb chop": "羊排", "lamb chops": "羊排", "mutton": "羊肉",
    "ribs": "肋排", "rib": "肋排", "beef ribs": "牛肋排", "spare ribs": "猪肋排",
    "goat": "山羊肉", "veal": "小牛肉", "chicken": "鸡肉", "turkey": "火鸡", "pork": "猪肉", "bacon": "培根",
    "sausage": "香肠", "chorizo": "西班牙辣肠", "ham": "火腿", "egg": "蛋", "eggs": "蛋", "tofu": "豆腐",
    # 做法
    "roasted": "烤", "roast": "烤", "oven roasted": "烤", "grilled": "烤", "baked": "焗", "broiled": "炙烤",
    "blackened": "香料焦烤", "seared": "香煎", "pan seared": "香煎", "pan fried": "煎", "fried": "炸",
    "deep fried": "炸", "crispy": "香脆", "crusted": "裹皮", "battered": "裹面糊", "beer battered": "啤酒面糊",
    "breaded": "裹面包糠", "braised": "炖", "stewed": "炖", "slow cooked": "慢炖", "slow roasted": "慢烤",
    "smoked": "烟熏", "poached": "水煮", "steamed": "清蒸", "sauteed": "嫩煎", "stir fried": "炒",
    "stir fry": "炒", "glazed": "", "marinated": "腌", "rubbed": "", "spiced": "香料", "spice": "香料",
    "pulled": "手撕", "shredded": "手撕", "stuffed": "酿", "loaded": "满料", "chopped": "切碎",
    "scrambled": "炒", "sliced": "切片", "carved": "现切", "char grilled": "炭烤", "charred": "炙烤",
    # 口味与产地
    "spicy": "香辣", "hot": "辣", "sweet": "甜", "sour": "酸", "sweet and sour": "糖醋", "sweet chili": "甜辣",
    "garlic": "蒜香", "herb": "香草", "herbs": "香草", "herbed": "香草", "lemon": "柠檬", "lime": "青柠",
    "honey": "蜂蜜", "ginger": "姜", "sesame": "芝麻", "soy": "酱油", "teriyaki": "照烧", "miso": "味噌",
    "white miso": "白味噌", "chermoula": "北非香草酱", "turkish": "土耳其",
    "lebanese": "黎巴嫩", "persian": "波斯", "spanish": "西班牙", "french": "法式", "cantonese": "粤式",
    "pickled": "腌", "veggie": "蔬菜", "gouda": "高达芝士", "gluten free": "无麸质", "dairy free": "无乳制品", "halal": "清真", "provolone": "波罗伏洛芝士", "mozzarella": "马苏里拉芝士", "cheddar": "切达芝士",
    "green beans": "四季豆", "bok choy": "小白菜", "eggplant": "茄子", "zucchini": "西葫芦", "asparagus": "芦笋",
    "curry": "咖喱", "green curry": "青咖喱", "red curry": "红咖喱", "yellow curry": "黄咖喱", "coconut": "椰香",
    "pesto": "青酱", "cajun": "卡真", "creole": "克里奥尔", "jerk": "牙买加香辣", "tandoori": "唐杜里",
    "tikka masala": "玛莎拉", "masala": "玛莎拉", "korean": "韩式", "thai": "泰式", "chinese": "中式",
    "japanese": "日式", "mexican": "墨西哥", "italian": "意式", "greek": "希腊", "mediterranean": "地中海",
    "cuban": "古巴", "peruvian": "秘鲁", "moroccan": "摩洛哥", "indian": "印度", "vietnamese": "越南",
    "jamaican": "牙买加", "southern": "南方", "new england": "新英格兰", "baja": "下加州", "hawaiian": "夏威夷",
    "szechuan": "川味", "sichuan": "川味", "kung pao": "宫保", "general tso": "左宗棠", "orange": "橙香",
    "bbq": "烧烤", "barbecue": "烧烤", "barbeque": "烧烤", "barbequed": "烧烤", "barbecued": "烧烤",
    "chipotle": "烟熏辣椒", "cranberry": "蔓越莓", "maple": "枫糖", "mustard": "芥末", "dijon": "第戎芥末",
    "balsamic": "意大利黑醋", "butter": "黄油", "brown butter": "焦黄油", "cream": "奶油", "creamy": "奶油",
    "cheese": "芝士", "cheesy": "芝士", "parmesan": "帕玛森芝士", "feta": "菲达芝士", "yuzu": "柚子",
    "wasabi": "芥末", "sriracha": "是拉差辣酱", "buffalo": "水牛城辣", "chimichurri": "阿根廷青酱",
    "gremolata": "意式柠檬香草碎", "puttanesca": "意式番茄橄榄", "piccata": "柠檬刺山柑", "francaise": "法式蛋煎",
    "marsala": "马沙拉酒", "scampi": "蒜香黄油", "alfredo": "奶油白酱", "marinara": "番茄酱",
    "pomodoro": "番茄酱", "provencal": "普罗旺斯", "au jus": "原汁", "espresso": "咖啡", "smoky": "烟熏",
    "tomato": "番茄", "tomatoes": "番茄", "mushroom": "蘑菇", "mushrooms": "蘑菇", "onion": "洋葱",
    "onions": "洋葱", "pepper": "彩椒", "peppers": "彩椒", "bell pepper": "彩椒", "black pepper": "黑胡椒",
    "broccoli": "西兰花", "spinach": "菠菜", "potato": "土豆", "potatoes": "土豆", "vegetable": "蔬菜",
    "vegetables": "蔬菜", "veggies": "蔬菜", "kale": "羽衣甘蓝", "cabbage": "卷心菜", "corn": "玉米",
    "cornmeal": "玉米粉", "beans": "豆", "black bean": "黑豆", "black beans": "黑豆", "avocado": "牛油果",
    "cilantro": "香菜", "basil": "罗勒", "scallion": "葱", "scallions": "葱", "olive": "橄榄", "olives": "橄榄",
    "celeriac": "根芹菜", "pineapple": "菠萝", "mango": "芒果", "peanut": "花生", "cashew": "腰果",
    "red wine": "红酒", "white wine": "白葡萄酒", "wine": "葡萄酒", "beer": "啤酒", "bourbon": "波本",
    "classic": "经典", "house": "自制", "homemade": "自制", "house made": "自制", "chefs": "主厨",
    "chefs choice": "主厨精选", "fresh": "新鲜", "wild": "野生", "atlantic": "大西洋", "pacific": "太平洋",
    "local": "本地", "mini": "迷你", "jumbo": "大", "style": "风味", "traditional": "传统", "street": "街头",
    # 菜式
    "rice": "米饭", "fried rice": "炒饭", "noodles": "面", "noodle": "面", "rice noodles": "米粉",
    "pasta": "意面", "spaghetti": "意大利面", "linguine": "扁意面", "ziti": "通心粉", "penne": "通心粉",
    "mac and cheese": "芝士通心粉", "salad": "沙拉", "slaw": "卷心菜沙拉", "coleslaw": "卷心菜沙拉",
    "soup": "汤", "chowder": "浓汤", "bisque": "浓汤", "stew": "炖菜", "chili": "辣椒", "sandwich": "三明治",
    "sub": "潜艇堡", "grinder": "潜艇堡", "hoagie": "潜艇堡", "wrap": "卷饼", "burrito": "墨西哥卷饼",
    "taco": "塔可", "tacos": "塔可", "quesadilla": "墨西哥芝士饼", "bowl": "饭", "poke": "波奇",
    "rice bowl": "盖饭", "kebab": "烤串", "kebabs": "烤串", "skewer": "串", "skewers": "串", "pie": "派",
    "melt": "芝士烤三明治", "slider": "迷你汉堡", "sliders": "迷你汉堡", "cakes": "饼", "cake": "饼",
    "fillet": "鱼排", "filet": "鱼排", "fillets": "鱼排", "bites": "块", "nuggets": "块", "tenders": "条",
    "strips": "条", "tips": "块", "medallions": "圆排", "gravy": "肉汁", "sauce": "酱", "salsa": "莎莎酱",
    "aioli": "蒜泥蛋黄酱", "remoulade": "雷莫拉德酱", "tartar sauce": "塔塔酱", "crema": "奶油酱",
    "pico de gallo": "墨西哥番茄莎莎", "stir fry": "炒", "curry bowl": "咖喱饭", "plate": "套餐",
    "platter": "拼盘", "frites": "薯条", "fries": "薯条", "chips": "薯条", "grits": "玉米粥",
    "po boy": "三明治", "flatbread": "薄饼", "pita": "皮塔饼", "naan": "馕", "tortilla": "玉米饼",
    "bun": "包", "roll": "卷", "hash": "碎炒", "casserole": "焗菜", "risotto": "意式烩饭", "pho": "河粉",
    "ramen": "拉面", "udon": "乌冬面", "lo mein": "捞面", "chow mein": "炒面", "dumplings": "饺子",
    "gumbo": "秋葵浓汤", "jambalaya": "什锦饭", "paella": "西班牙海鲜饭", "tagine": "塔吉锅", "gyro": "希腊烤肉卷",
    "shawarma": "沙威玛", "kofta": "肉丸串", "empanadas": "馅酥饺", "enchiladas": "墨西哥卷饼",
    "fajitas": "法士达", "tzatziki": "希腊酸奶黄瓜酱", "hummus": "鹰嘴豆泥", "rice pilaf": "抓饭",
    "couscous": "古斯米", "quinoa": "藜麦", "polenta": "玉米糊", "mashed potatoes": "土豆泥", "nachos": "玉米片", "lettuce wraps": "生菜包",
}
SKIP = {"the", "a", "of", "&", "and", "ysc", "fresko",
        # 有的学院会把自己的名字写进菜名（如 "Pierson Lemon Herb Salmon"），翻译时略过
        "pierson", "berkeley", "branford", "davenport", "morse", "saybrook", "silliman", "trumbull",
        "stiles", "hopper", "franklin", "murray", "dwight", "edwards", "jonathan", "ezra", "grace",
        "benjamin", "pauli", "timothy", "td", "je", "bf", "pm", "gh"}  # 品牌名、前缀直接跳过
JOIN = {"with", "w", "over", "on", "atop", "served", "topped", "in"}  # 「主菜 配 配菜」


def norm(s):
    s = s.lower().replace("’", "'").replace("`", "'")
    s = re.sub(r"'s\b", "s", s)
    s = re.sub(r"[^a-z0-9& ]+", " ", s.replace("'", ""))
    return re.sub(r"\s+", " ", s).strip()


_PH = sorted(WORDS, key=lambda k: -len(k.split()))
_MAXN = max(len(k.split()) for k in WORDS)


METHODS = {"烤", "焗", "炙烤", "香料焦烤", "香煎", "煎", "炸", "炖", "慢炖", "慢烤", "烟熏", "水煮", "清蒸",
           "嫩煎", "炒", "炭烤", "腌", "手撕"}
PROTEIN = re.compile("鱼|虾|贝|蛤|蚝|蟹|鱿|章鱼|海鲜|牛|羊|鸡|猪|火鸡|培根|香肠|豆腐|肉")


def _order(out):
    # 「Grilled Lemon Herb Salmon」→ 柠檬香草烤三文鱼：做法挪到第一个肉/海鲜前面
    if len(out) >= 3 and out[0] in METHODS:
        j = next((k for k in range(1, len(out)) if PROTEIN.search(out[k])), None)
        if j and j > 1:
            out = out[1:j] + [out[0]] + out[j:]
    return out


def _part(words):
    out, i = [], 0
    while i < len(words):
        w = words[i]
        if w in SKIP or w.isdigit():
            i += 1
            continue
        for n in range(min(_MAXN, len(words) - i), 0, -1):
            k = " ".join(words[i:i + n])
            if k in DISHES and n > 1:
                out.append(DISHES[k]); i += n; break
            if k in WORDS:
                z = WORDS[k]
                if not (z == "鱼" and out and out[-1].endswith("鱼")):
                    out.append(z)
                i += n
                break
        else:
            return None
    return "".join(_order(out)) or None


def translate(name):
    """返回中文名，认不全就返回 None。"""
    n = norm(name)
    if not n:
        return None
    if n in DISHES:
        return DISHES[n]
    # 逗号前后各自翻译（如 "Peppers, Onions, Tomatoes"）
    words = n.split()
    groups, cur = [], []
    for w in words:
        if w in JOIN:
            if cur:
                groups.append(cur)
            cur = []
        else:
            cur.append(w)
    if cur:
        groups.append(cur)
    parts = []
    for g in groups:
        k = " ".join(g)
        z = DISHES.get(k) or _part(g)
        if not z:
            return None
        parts.append(z)
    return "配".join(parts) if parts else None
