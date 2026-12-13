import { type Product } from '@/core/catalog'

const pictures:[RegExp,string][]=[
  [/牛乳|牛奶/,'milk'],[/吐司|土司|面包/,'loaf'],[/可颂|牛角包/,'croissant'],
  [/苹果|红富士/,'apple'],[/气泡水|苏打水/,'soda'],[/大米|糙米|小米|面粉/,'rice'],
  [/咖啡/,'coffee'],[/三文鱼|鱼柳/,'fish'],[/酸奶|酸乳/,'yogurt'],[/砂糖橘|蜜橘|蜜柑|橙子/,'citrus'],
  [/鸡蛋|鸭蛋/,'eggs'],[/抽纸|面巾纸/,'paper'],[/曲奇|饼干/,'cookies'],[/海苔/,'nori'],
  [/乌龙茶|原叶茶|茉莉茶|绿茶/,'tea'],[/西兰花|花椰菜/,'broccoli'],[/保冷袋|购物袋/,'bag'],
  [/牛肉面|方便面|米线/,'noodles'],[/饮用水|矿泉水|纯净水/,'water'],[/奶油/,'cream'],
]
export function packageArt(product:Product) {
  return pictures.find(([pattern])=>pattern.test(product.name))?.[1]
}
export const departmentInk:Record<string,string>={
  冷藏乳品:'#3974a6',现烤烘焙:'#ac642b',新鲜果蔬:'#478156',冲调饮料:'#22818b',
  粮油调味:'#ac7929',肉禽水产:'#c9674c',日用家清:'#4a819d',休闲零食:'#af6155',
  方便食品:'#b86a3a',厨房餐具:'#506780',冷冻食品:'#448797',个护洗护:'#8365a2',
  办公文具:'#55719a',宠物用品:'#9b7051',婴童用品:'#b95f7e',茶叶茶具:'#548665',
}
