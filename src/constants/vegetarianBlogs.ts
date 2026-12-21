export type BlogTag = 'Tất cả' | 'Dễ cho người mới' | 'Món nước' | 'Món khô' | 'Nhanh gọn'

export type BlogFilterTag = Exclude<BlogTag, 'Tất cả'>

export const BLOG_FILTER_TAGS: BlogTag[] = [
  'Tất cả',
  'Dễ cho người mới',
  'Món nước',
  'Món khô',
  'Nhanh gọn',
]

export interface OnPlatformIngredient {
  /** Mã tham chiếu trong tài liệu (p01, p06, ...) */
  code: string
  /** Tên sản phẩm chuẩn trên Sàn Chay để map với API /products/search */
  productName: string
  /** Định lượng trong công thức */
  recipeQuantity: string
  /** Số lượng mặc định khi chọn mua trên sàn */
  defaultQuantity: number
}

export interface VegetarianBlog {
  id: string
  slug: string
  title: string
  subtitle: string
  coverImage: string
  cookTime: string
  difficulty: string
  servings: string
  tags: BlogFilterTag[]
  summary: string
  whyBeginner: string
  onPlatformIngredients: OnPlatformIngredient[]
  freshIngredients: string[]
  prepSteps: string[]
  steps: { title: string; detail: string }[]
  tips: string[]
  result: string
  storage: string
  note?: string
  sourceName: string
  sourceUrl: string
}

export const VEGETARIAN_BLOGS: VegetarianBlog[] = [
  {
    id: '01',
    slug: 'dau-hu-sot-ca-chua',
    title: 'Đậu hũ sốt cà chua',
    subtitle: 'Món chay “nhập môn” ai cũng nấu được',
    coverImage: '/blogs/image1.png',
    cookTime: '20 phút',
    difficulty: 'Dễ',
    servings: '2 người',
    tags: ['Dễ cho người mới', 'Món khô', 'Nhanh gọn'],
    summary:
      'Nếu bạn mới bắt đầu ăn chay và chưa biết nấu gì cho bữa tối, đậu hũ sốt cà chua là lựa chọn an toàn nhất. Đậu hũ chiên vàng bên ngoài, mềm bên trong, quyện trong lớp sốt cà chua chua ngọt màu đỏ cam rất bắt mắt. Món này chỉ cần một chảo, nguyên liệu có sẵn ở chợ, và gần như không thể thất bại.',
    whyBeginner:
      'Không cần kỹ thuật khó, nguyên liệu rẻ, giàu đạm thực vật và rất “đưa cơm”. Đây cũng là món giúp người mới quen với việc dùng nước tương và bột nêm chay thay cho nước mắm.',
    onPlatformIngredients: [
      {
        code: 'p01',
        productName: 'Nước tương đậu nành lên men tự nhiên',
        recipeQuantity: '1 thìa canh',
        defaultQuantity: 1,
      },
      {
        code: 'p06',
        productName: 'Bột nêm nấm hương',
        recipeQuantity: '1/2 thìa cà phê',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '3 bìa đậu hũ trắng (khoảng 450 g)',
      '3 quả cà chua chín đỏ',
      '1 thìa cà phê đường, 3 thìa canh dầu ăn',
      'Vài cọng ngò (rau mùi), tiêu xay',
    ],
    prepSteps: [
      'Đậu hũ cắt miếng vuông khoảng 3 cm, dùng khăn giấy thấm bớt nước để khi chiên không bị bắn dầu.',
      'Cà chua rửa sạch, bổ đôi, bỏ bớt hạt rồi băm nhỏ. Muốn sốt mịn hơn có thể trụng nước sôi rồi bóc vỏ.',
      'Ngò rửa sạch, cắt khúc ngắn.',
    ],
    steps: [
      {
        title: 'Chiên đậu hũ',
        detail:
          'Đặt chảo lên bếp, cho khoảng 3 thìa canh dầu ăn vào và đun ở lửa vừa đến khi dầu nóng (thả thử một mẩu đậu nhỏ thấy sủi bọt quanh viền là được). Xếp từng miếng đậu vào chảo, để cách nhau để đậu không dính vào nhau. Chiên khoảng 2–3 phút mỗi mặt, dùng đũa trở nhẹ tay cho các mặt đều vàng ruộm. Vớt đậu ra đĩa có lót giấy thấm dầu.',
      },
      {
        title: 'Xào cà chua làm sốt',
        detail:
          'Chắt bớt dầu, chỉ để lại khoảng 1 thìa trong chảo. Cho cà chua băm vào, đảo đều ở lửa vừa. Vừa xào vừa dùng muôi ấn dẹp cà chua để cà nhanh nhừ và ra nước. Sau khoảng 4–5 phút, cà chua chuyển sang màu đỏ sậm và sánh lại thành sốt.',
      },
      {
        title: 'Nêm gia vị cho sốt',
        detail:
          'Thêm vào chảo 1 thìa canh nước tương, 1/2 thìa cà phê bột nêm nấm hương, 1 thìa cà phê đường và 3–4 thìa canh nước lọc. Khuấy đều cho gia vị tan hết. Nếm thử: sốt nên có vị chua nhẹ của cà, mặn vừa và hậu ngọt. Nếu sốt quá chua thì thêm một chút đường, nếu nhạt thì thêm vài giọt nước tương.',
      },
      {
        title: 'Rim đậu với sốt',
        detail:
          'Cho đậu hũ đã chiên vào chảo, dùng muôi rưới sốt phủ đều lên mặt đậu thay vì đảo mạnh để đậu không bị vỡ. Hạ lửa nhỏ, rim khoảng 5 phút. Trong lúc rim, thỉnh thoảng lắc nhẹ chảo để sốt thấm vào đậu và không bị dính đáy.',
      },
      {
        title: 'Hoàn thành và trình bày',
        detail:
          'Khi sốt đã sệt lại và bám đều quanh miếng đậu thì tắt bếp. Múc đậu ra đĩa, rưới phần sốt còn lại lên trên, rắc tiêu xay và ngò cắt nhỏ. Dùng ngay khi còn nóng cùng cơm trắng.',
      },
    ],
    tips: [
      'Chọn cà chua chín cây, màu đỏ đậm thì sốt sẽ đỏ đẹp mà không cần thêm màu.',
      'Đậu hũ nên thấm thật khô trước khi chiên để lớp vỏ giòn và không bị văng dầu.',
      'Muốn sốt bóng hơn, cuối cùng hòa 1/2 thìa bột năng với chút nước rồi cho vào.',
    ],
    result:
      'Đậu hũ vàng ruộm, mềm, thấm đều sốt cà chua sánh mịn, vị chua ngọt hài hòa. Ăn nóng với cơm trắng là ngon nhất.',
    storage:
      'Để nguội, cho vào hộp kín, bảo quản ngăn mát tủ lạnh tối đa 2 ngày; hâm lại bằng chảo hoặc lò vi sóng.',
    note: 'Lưu ý từ Sàn Chay: Bột nêm nấm hương trên sàn có hành và tỏi. Nếu ăn chay không ngũ vị tân, bỏ bột nêm và thay bằng một chút muối và đường.',
    sourceName: 'Điện Máy Xanh — Vào Bếp',
    sourceUrl:
      'https://www.dienmayxanh.com/vao-bep/cach-lam-dau-hu-sot-ca-chua-chay-don-gian-de-lam-cho-bua-com-10227',
  },
  {
    id: '02',
    slug: 'nam-rom-kho-tieu',
    title: 'Nấm rơm kho tiêu',
    subtitle: 'Món kho chay đậm đà cho ngày se lạnh',
    coverImage: '/blogs/image2.png',
    cookTime: '25 phút',
    difficulty: 'Dễ',
    servings: '2 người',
    tags: ['Dễ cho người mới', 'Món khô', 'Nhanh gọn'],
    summary:
      'Nấm rơm có vị ngọt tự nhiên và độ dai giòn rất giống “thịt”, nên là nguyên liệu quen thuộc trong bếp chay. Khi kho với nước tương và thật nhiều tiêu, nấm thấm vị mặn ngọt, cay nồng, nước kho sánh lại óng ánh — chỉ nhìn đã muốn ăn thêm một chén cơm.',
    whyBeginner:
      'Món kho không cần canh lửa liên tục, sai một chút về gia vị vẫn dễ chỉnh lại. Có thể dùng nấm rơm tươi hoặc nấm đóng hộp để tiết kiệm thời gian sơ chế.',
    onPlatformIngredients: [
      {
        code: 'p18',
        productName: 'Nấm rơm đóng hộp',
        recipeQuantity: '1 hộp (hoặc 300 g nấm tươi)',
        defaultQuantity: 1,
      },
      {
        code: 'p01',
        productName: 'Nước tương đậu nành lên men tự nhiên',
        recipeQuantity: '2 thìa canh',
        defaultQuantity: 1,
      },
      {
        code: 'p07',
        productName: 'Nước mắm chay',
        recipeQuantity: '1 thìa canh',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '1 thìa canh đường, 1 thìa cà phê tiêu xay',
      '2 thìa canh dầu ăn, 1 quả ớt, vài cọng ngò',
    ],
    prepSteps: [
      'Nấm rơm tươi: cắt bỏ phần chân dính đất, ngâm nước muối loãng 10 phút rồi rửa lại, để ráo. Nấm đóng hộp: chắt bỏ nước, tráng qua nước sôi.',
      'Ướp nấm với nước tương, nước mắm chay, đường và 1/2 lượng tiêu trong 10–15 phút cho thấm.',
    ],
    steps: [
      {
        title: 'Sơ chế và ướp nấm',
        detail:
          'Nấm sau khi làm sạch để thật ráo nước, nếu nấm to thì bổ đôi để nấm nhanh thấm. Cho nấm vào tô, thêm 2 thìa canh nước tương, 1 thìa canh nước mắm chay, 1 thìa canh đường và một nửa lượng tiêu. Trộn đều, để khoảng 10–15 phút cho nấm ngấm gia vị.',
      },
      {
        title: 'Xào săn nấm',
        detail:
          'Bắc nồi đất hoặc nồi nhỏ lên bếp, cho 2 thìa canh dầu ăn vào đun nóng. Gắp phần nấm (chưa đổ nước ướp) vào nồi, đảo đều ở lửa vừa khoảng 2 phút. Nấm sẽ ra bớt nước và săn lại, khi kho sẽ dai và không bị nhũn.',
      },
      {
        title: 'Kho nấm',
        detail:
          'Đổ phần nước ướp còn lại vào nồi, thêm khoảng 50 ml nước lọc. Đun đến khi sôi thì hạ lửa nhỏ, kho liu riu khoảng 10–15 phút. Thỉnh thoảng đảo nhẹ và dùng muôi rưới nước kho lên nấm để nấm thấm đều màu.',
      },
      {
        title: 'Canh độ sệt và nêm lại',
        detail:
          'Khi nước kho rút còn khoảng một phần ba và bắt đầu sánh lại, bám quanh nấm thì nếm thử. Món nên có vị mặn ngọt hài hòa và cay nồng của tiêu. Nếu nhạt có thể thêm chút nước tương, nếu quá mặn thì thêm vài thìa nước và đun thêm một chút.',
      },
      {
        title: 'Hoàn thành',
        detail:
          'Rắc phần tiêu còn lại, cho ớt cắt lát vào rồi tắt bếp. Để nồi thêm 2–3 phút cho tiêu dậy mùi, sau đó rắc ngò lên trên. Món ngon nhất khi ăn nóng với cơm trắng và rau luộc.',
      },
    ],
    tips: [
      'Kho bằng nồi đất giữ nhiệt tốt, nấm thấm và thơm hơn.',
      'Đừng kho lửa lớn: đường dễ cháy làm món bị đắng.',
      'Thêm vài miếng đậu hũ chiên vào kho chung để món no hơn.',
    ],
    result:
      'Nấm rơm nâu óng, dai giòn, thấm vị mặn ngọt, thơm cay mùi tiêu. Ăn kèm cơm nóng và rau luộc.',
    storage: 'Bảo quản ngăn mát 2–3 ngày. Món kho để qua đêm càng thấm vị.',
    sourceName: 'FPT Shop — Tin tức',
    sourceUrl: 'https://fptshop.com.vn/tin-tuc/dien-may/nam-rom-kho-tieu-163956',
  },
  {
    id: '03',
    slug: 'canh-chua-chay',
    title: 'Canh chua chay',
    subtitle: 'Vị chua ngọt miền Tây, thanh mát cả nhà mê',
    coverImage: '/blogs/image3.jpg',
    cookTime: '30 phút',
    difficulty: 'Dễ',
    servings: '3–4 người',
    tags: ['Dễ cho người mới', 'Món nước'],
    summary:
      'Canh chua là món không thể thiếu trong mâm cơm Nam Bộ. Phiên bản chay thay cá bằng đậu hũ chiên và nấm, nhưng vẫn giữ trọn vị chua thanh của me, vị ngọt của thơm (dứa) và cà chua, cùng mùi thơm đặc trưng của rau om, ngò gai.',
    whyBeginner:
      'Nấu nhanh, nhiều rau, nhẹ bụng, rất hợp những ngày nóng. Các bước đơn giản: chỉ cần nấu nước dùng chua ngọt rồi lần lượt thả nguyên liệu vào.',
    onPlatformIngredients: [
      {
        code: 'p18',
        productName: 'Nấm rơm đóng hộp',
        recipeQuantity: '1/2 hộp',
        defaultQuantity: 1,
      },
      {
        code: 'p07',
        productName: 'Nước mắm chay',
        recipeQuantity: '2 thìa canh',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '2 bìa đậu hũ',
      '30 g me chua, 1/4 trái thơm (dứa), 2 quả cà chua',
      '1 cây bạc hà (dọc mùng), 5 trái đậu bắp, 100 g giá đỗ',
      '1–2 thìa canh đường, rau om, ngò gai, ớt',
    ],
    prepSteps: [
      'Đậu hũ cắt miếng vừa ăn, chiên sơ cho vàng mặt.',
      'Me ngâm với 1 chén nước nóng, dầm nát rồi lọc lấy nước, bỏ hạt.',
      'Thơm cắt lát mỏng; cà chua bổ múi cau; đậu bắp cắt xéo; bạc hà tước vỏ, cắt xéo, bóp chút muối rồi rửa lại.',
      'Rau om và ngò gai rửa sạch, cắt nhỏ.',
    ],
    steps: [
      {
        title: 'Xào thơm và cà chua',
        detail:
          'Bắc nồi lên bếp, cho 1 thìa canh dầu ăn vào đun nóng. Cho thơm (dứa) và một nửa lượng cà chua vào xào ở lửa vừa khoảng 2 phút đến khi thơm dậy mùi và cà chua hơi mềm. Bước này giúp nước canh có màu đẹp và vị ngọt tự nhiên.',
      },
      {
        title: 'Nấu nước dùng',
        detail:
          'Đổ khoảng 1 lít nước vào nồi, đậy nắp và đun đến khi sôi. Có thể dùng nước luộc rau củ hoặc nước hầm củ cải để nước canh ngọt hơn.',
      },
      {
        title: 'Tạo vị chua và nêm nếm',
        detail:
          'Khi nước sôi, cho nước cốt me vào trước, sau đó thả nấm rơm và đậu hũ chiên. Nêm 2 thìa canh nước mắm chay và 1–2 thìa canh đường. Khuấy đều rồi nếm: nước canh cần có vị chua thanh, ngọt dịu và mặn vừa. Thiếu chua thì thêm nước me, thiếu ngọt thì thêm đường.',
      },
      {
        title: 'Cho rau củ vào nồi',
        detail:
          'Khi nước sôi lại, lần lượt thả đậu bắp, bạc hà (dọc mùng) và phần cà chua còn lại. Nấu thêm khoảng 2 phút, vừa đủ để đậu bắp chín tới mà vẫn giữ màu xanh và độ giòn.',
      },
      {
        title: 'Hoàn thành',
        detail:
          'Tắt bếp, cho giá đỗ, rau om, ngò gai và ớt cắt lát vào, đảo nhẹ. Múc canh ra tô ngay khi còn nóng. Ăn kèm cơm trắng và nước tương ớt.',
      },
    ],
    tips: [
      'Cho rau vào sau cùng và tắt bếp ngay để rau giữ độ giòn, màu xanh đẹp.',
      'Có thể thay me bằng bột me hoặc vài lát khế chua.',
      'Muốn nước dùng ngọt sâu hơn, nấu nước từ củ cải trắng và bắp trước.',
    ],
    result:
      'Nồi canh màu cam nhạt, vị chua ngọt hài hòa, rau giòn, đậu hũ mềm béo, thơm mùi rau om.',
    storage:
      'Canh chua ngon nhất khi ăn ngay. Nếu còn dư, cất phần nước riêng, khi ăn đun sôi lại rồi mới cho rau mới.',
    sourceName: 'Điện Máy Xanh — Vào Bếp',
    sourceUrl:
      'https://www.dienmayxanh.com/vao-bep/cach-nau-canh-chua-chay-thom-ngon-thanh-dam-cho-gi-02821',
  },
  {
    id: '04',
    slug: 'mien-xao-nam-huong-moc-nhi',
    title: 'Miến xào nấm hương mộc nhĩ',
    subtitle: '25 phút cho bữa trưa nhẹ nhàng',
    coverImage: '/blogs/image4.jpg',
    cookTime: '25 phút',
    difficulty: 'Dễ',
    servings: '2 người',
    tags: ['Dễ cho người mới', 'Món khô', 'Nhanh gọn'],
    summary:
      'Sợi miến dong dai trong, quyện với nấm hương thơm, mộc nhĩ giòn sần sật và rau củ nhiều màu — miến xào chay vừa đẹp mắt vừa no lâu. Đây là món khô dễ mang theo đi làm, đi học.',
    whyBeginner:
      'Hầu hết nguyên liệu là đồ khô, để được lâu, có sẵn trong tủ bếp. Chỉ cần ngâm, cắt và xào trong một chảo.',
    onPlatformIngredients: [
      {
        code: 'p16',
        productName: 'Miến đậu xanh',
        recipeQuantity: '1 gói (150 g)',
        defaultQuantity: 1,
      },
      {
        code: 'p21',
        productName: 'Nấm hương khô',
        recipeQuantity: '5–6 tai',
        defaultQuantity: 1,
      },
      {
        code: 'p22',
        productName: 'Mộc nhĩ đen khô',
        recipeQuantity: '1 nắm',
        defaultQuantity: 1,
      },
      {
        code: 'p01',
        productName: 'Nước tương đậu nành lên men tự nhiên',
        recipeQuantity: '2 thìa canh',
        defaultQuantity: 1,
      },
      {
        code: 'p10',
        productName: 'Dầu mè nguyên chất',
        recipeQuantity: '1 thìa canh',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '1 củ cà rốt, 100 g giá đỗ, vài cọng cải ngọt',
      '1 thìa cà phê đường, tiêu xay',
    ],
    prepSteps: [
      'Ngâm nấm hương và mộc nhĩ trong nước ấm khoảng 20 phút cho nở, cắt bỏ chân rồi thái sợi.',
      'Ngâm miến trong nước thường 10 phút cho mềm, vớt ra để ráo, cắt ngắn bằng kéo.',
      'Cà rốt thái sợi, cải ngọt cắt khúc, giá rửa sạch.',
    ],
    steps: [
      {
        title: 'Sơ chế nấm và miến',
        detail:
          'Sau khi ngâm, cắt bỏ phần chân cứng của nấm hương và mộc nhĩ rồi thái sợi mỏng. Miến ngâm đủ mềm thì vớt ra rổ, để thật ráo, dùng kéo cắt thành các đoạn dài khoảng 15–20 cm để khi xào dễ đảo và không bị vón.',
      },
      {
        title: 'Xào rau củ',
        detail:
          'Đặt chảo lên bếp ở lửa vừa, cho 1 thìa canh dầu mè vào. Khi dầu nóng, cho cà rốt thái sợi vào xào khoảng 1 phút đến khi cà rốt hơi mềm và dầu có màu cam nhạt.',
      },
      {
        title: 'Xào nấm hương và mộc nhĩ',
        detail:
          'Cho tiếp nấm hương và mộc nhĩ vào chảo, đảo đều khoảng 2 phút đến khi nấm dậy mùi thơm. Thêm 1 thìa canh nước tương vào, đảo nhanh để nấm thấm màu.',
      },
      {
        title: 'Cho miến vào xào',
        detail:
          'Cho miến vào chảo cùng 1 thìa canh nước tương còn lại, 1 thìa cà phê đường và 2–3 thìa canh nước lọc. Dùng hai chiếc đũa dài đảo nhanh tay, nhấc sợi miến lên cao rồi thả xuống để miến tơi và thấm đều màu nước tương. Xào khoảng 2–3 phút đến khi miến trong và mềm.',
      },
      {
        title: 'Thêm rau và hoàn thành',
        detail:
          'Cho cải ngọt vào đảo thêm khoảng 1 phút. Tắt bếp, thêm giá đỗ, rắc tiêu và trộn đều nhờ hơi nóng còn lại trong chảo để giá chín tới mà vẫn giòn. Gắp miến ra đĩa và dùng ngay.',
      },
    ],
    tips: [
      'Không ngâm miến quá lâu, sợi sẽ nát và dính khi xào.',
      'Đảo miến bằng đũa thay vì muôi để sợi không bị đứt.',
      'Thêm đậu hũ chiên thái sợi để món giàu đạm hơn.',
    ],
    result:
      'Sợi miến bóng, tơi, không dính, thơm mùi dầu mè và nấm hương, rau củ còn giòn.',
    storage: 'Ăn ngay là ngon nhất; nếu mang đi, để nguội rồi đóng hộp, dùng trong ngày.',
    note: 'Lưu ý từ Sàn Chay: Nếu ăn chay không ngũ vị tân, đừng thêm hẹ hay hành lá khi trang trí.',
    sourceName: 'VnExpress Cooking',
    sourceUrl: 'https://vnexpress.net/mien-xao-chay-thanh-dam-4399523.html',
  },
  {
    id: '05',
    slug: 'bun-ca-ri-chay',
    title: 'Bún cà ri chay',
    subtitle: 'Béo thơm nước cốt dừa, ấm bụng ngày mưa',
    coverImage: '/blogs/image5.jpg',
    cookTime: '40 phút',
    difficulty: 'Trung bình',
    servings: '3 người',
    tags: ['Món nước'],
    summary:
      'Cà ri chay mang hương vị đậm đà của bột cà ri, vị béo ngậy của nước cốt dừa và vị bùi của khoai lang, cà rốt. Ăn với bún, bánh mì hay cơm đều hợp, là món “đãi khách” rất được lòng cả người không ăn chay.',
    whyBeginner:
      'Nếu dùng cà ri chay đóng hộp, bạn chỉ cần nấu rau củ cho mềm rồi đổ vào — rất nhanh. Muốn tự nấu từ đầu, công thức bên dưới cũng có hướng dẫn.',
    onPlatformIngredients: [
      {
        code: 'p20',
        productName: 'Cà ri chay nước cốt dừa đóng hộp',
        recipeQuantity: '1 hộp (400 g)',
        defaultQuantity: 1,
      },
      {
        code: 'p15',
        productName: 'Bún gạo khô',
        recipeQuantity: '1 gói (300 g)',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '1 củ khoai lang, 1 củ cà rốt, 2 bìa đậu hũ chiên',
      '2 cây sả, 1 thìa cà phê muối, 1 thìa canh đường',
      'Rau quế, ớt, chanh',
    ],
    prepSteps: [
      'Khoai lang và cà rốt gọt vỏ, cắt khúc vừa ăn. Đậu hũ cắt miếng tam giác.',
      'Sả bỏ lá già, đập dập, cắt khúc.',
      'Bún gạo khô luộc theo hướng dẫn trên gói (khoảng 5–7 phút), xả nước lạnh, để ráo.',
    ],
    steps: [
      {
        title: 'Chiên sơ khoai và cà rốt',
        detail:
          'Cho 2 thìa canh dầu ăn vào chảo đun nóng, thả khoai lang và cà rốt vào chiên ở lửa vừa khoảng 3–4 phút, trở đều đến khi các mặt se lại và hơi vàng. Bước này giúp khoai và cà rốt giữ được hình khi nấu lâu. Vớt ra để ráo dầu.',
      },
      {
        title: 'Nấu nước dùng sả',
        detail:
          'Cho sả đã đập dập vào nồi cùng khoảng 500 ml nước, đun sôi trong 5 phút để nước dậy mùi thơm của sả.',
      },
      {
        title: 'Nấu chín rau củ',
        detail:
          'Thả khoai lang và cà rốt vào nồi, nấu ở lửa vừa khoảng 10 phút. Dùng đũa xiên thử, nếu đũa xuyên qua dễ dàng là khoai đã mềm.',
      },
      {
        title: 'Cho cà ri vào nồi',
        detail:
          'Đổ hộp cà ri chay vào nồi. Nếu tự nấu, hòa 2 thìa canh bột cà ri với 400 ml nước cốt dừa rồi đổ vào. Thêm đậu hũ chiên, nêm 1 thìa cà phê muối và 1 thìa canh đường, khuấy nhẹ cho đều. Từ lúc này để lửa nhỏ, không để nồi sôi bùng vì nước cốt dừa dễ bị tách béo.',
      },
      {
        title: 'Hoàn thành và dọn ra',
        detail:
          'Đun liu riu thêm khoảng 5 phút cho cà ri sánh lại và rau củ thấm vị rồi tắt bếp. Cho bún ra tô, chan cà ri và rau củ lên trên. Ăn kèm rau quế, vài lát ớt và vắt thêm chanh tùy khẩu vị.',
      },
    ],
    tips: [
      'Nước cốt dừa cho vào sau cùng và không đun sôi bùng để không bị tách béo.',
      'Có thể thêm khoai môn hoặc nấm để đổi vị.',
      'Ăn với bánh mì giòn cũng rất ngon.',
    ],
    result:
      'Nước cà ri vàng sánh, thơm mùi sả và cà ri, béo nhẹ; khoai bùi, cà rốt ngọt, đậu hũ thấm vị.',
    storage: 'Phần cà ri để ngăn mát 2 ngày; bún nên luộc mới khi ăn.',
    note: 'Lưu ý từ Sàn Chay: Cà ri chay đóng hộp trên sàn có tỏi. Ưu điểm: hai nguyên liệu trên sàn đều cùng một cửa hàng (Thiện Tâm Foods), nên chỉ mất một phí giao hàng.',
    sourceName: 'Điện Máy Xanh — Vào Bếp',
    sourceUrl:
      'https://www.dienmayxanh.com/vao-bep/cach-nau-ca-ri-chay-an-do-thom-ngon-don-gian-02812',
  },
  {
    id: '06',
    slug: 'pho-chay-nam',
    title: 'Phở chay nấm',
    subtitle: 'Nước dùng trong ngọt từ rau củ',
    coverImage: '/blogs/image6.jpg',
    cookTime: '45 phút',
    difficulty: 'Trung bình',
    servings: '2 người',
    tags: ['Món nước'],
    summary:
      'Ai nói ăn chay thì không được ăn phở? Bí quyết của phở chay nằm ở nồi nước dùng: hầm từ củ cải, cà rốt, bắp và nấm hương, thêm gừng, quế, hồi nướng thơm. Nước dùng trong, ngọt thanh mà vẫn thoảng mùi phở rất quen.',
    whyBeginner:
      'Món này cần thời gian hầm, nhưng mỗi bước đều đơn giản. Rất hợp cho bữa sáng cuối tuần.',
    onPlatformIngredients: [
      {
        code: 'p14',
        productName: 'Phở khô chay',
        recipeQuantity: '1 gói (200 g)',
        defaultQuantity: 1,
      },
      {
        code: 'p21',
        productName: 'Nấm hương khô',
        recipeQuantity: '5 tai',
        defaultQuantity: 1,
      },
      {
        code: 'p18',
        productName: 'Nấm rơm đóng hộp',
        recipeQuantity: '1/2 hộp',
        defaultQuantity: 1,
      },
      {
        code: 'p07',
        productName: 'Nước mắm chay',
        recipeQuantity: '2 thìa canh',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '1 củ cải trắng, 1 củ cà rốt, 1 trái bắp',
      '1 nhánh gừng, 2 hoa hồi, 1 thanh quế, 2 quả thảo quả',
      'Đậu hũ chiên, giá, rau quế, ngò gai, chanh, ớt',
    ],
    prepSteps: [
      'Củ cải, cà rốt gọt vỏ, cắt khúc lớn; bắp cắt khoanh.',
      'Nấm hương ngâm nước ấm 20 phút; nấm rơm chắt nước.',
      'Gừng, quế, hồi, thảo quả nướng hoặc rang trên chảo khô đến khi dậy mùi thơm, cho vào túi lọc.',
    ],
    steps: [
      {
        title: 'Nướng gia vị',
        detail:
          'Nướng gừng trên bếp hoặc chảo khô đến khi vỏ cháy xém, cạo bỏ phần cháy rồi đập dập. Rang quế, hồi, thảo quả trên chảo khô ở lửa nhỏ khoảng 2–3 phút đến khi dậy mùi thơm. Cho tất cả gia vị vào túi lọc.',
      },
      {
        title: 'Hầm nước dùng',
        detail:
          'Cho củ cải trắng, cà rốt, bắp, nấm hương và túi gia vị vào nồi cùng 1,5 lít nước. Đun lửa lớn đến khi sôi thì hạ lửa nhỏ, hầm khoảng 30 phút. Trong lúc hầm, thường xuyên hớt bọt để nước dùng được trong.',
      },
      {
        title: 'Nêm nước dùng',
        detail:
          'Vớt túi gia vị và phần rau củ ra. Nêm 2 thìa canh nước mắm chay, một chút muối và đường phèn, khuấy đều rồi nếm. Nước dùng nên có vị ngọt thanh từ rau củ, thoang thoảng mùi quế hồi.',
      },
      {
        title: 'Nấu nấm và đậu hũ',
        detail:
          'Cho nấm rơm và đậu hũ chiên cắt miếng vào nồi nước dùng, đun thêm khoảng 3 phút để nấm chín và đậu thấm vị.',
      },
      {
        title: 'Trụng bánh phở',
        detail:
          'Đun sôi một nồi nước khác, trụng bánh phở theo thời gian ghi trên gói (thường 3–5 phút) đến khi sợi mềm. Vớt ra, xả qua nước nóng và chia vào tô.',
      },
      {
        title: 'Hoàn thành',
        detail:
          'Xếp nấm rơm, nấm hương và đậu hũ lên mặt bánh phở. Chan nước dùng thật nóng vào tô. Ăn kèm giá, rau quế, ngò gai, chanh và ớt.',
      },
    ],
    tips: [
      'Hầm lửa nhỏ và hớt bọt thường xuyên để nước dùng trong.',
      'Nướng gia vị kỹ là bước quyết định mùi “phở”.',
      'Có thể thêm vài lát táo hoặc lê vào nồi để nước ngọt tự nhiên hơn.',
    ],
    result:
      'Nước dùng trong, ngọt thanh, thơm quế hồi; bánh phở mềm, nấm dai, đậu hũ béo.',
    storage:
      'Nước dùng để nguội, bảo quản ngăn mát 2–3 ngày hoặc ngăn đông đến 1 tháng.',
    sourceName: 'Điện Máy Xanh — Vào Bếp',
    sourceUrl:
      'https://www.dienmayxanh.com/vao-bep/cach-nau-pho-chay-don-gian-thanh-dam-thom-ngon-kho-cuong-02172',
  },
  {
    id: '07',
    slug: 'com-chien-rau-cu-chay',
    title: 'Cơm chiên rau củ chay',
    subtitle: '15 phút “giải cứu” cơm nguội',
    coverImage: '/blogs/image7.jpg',
    cookTime: '15 phút',
    difficulty: 'Rất dễ',
    servings: '2 người',
    tags: ['Dễ cho người mới', 'Món khô', 'Nhanh gọn'],
    summary:
      'Cơm nguội còn trong tủ lạnh? Đừng bỏ phí! Chỉ với vài loại rau củ, một ít nước tương và dầu mè, bạn có ngay đĩa cơm chiên chay tơi hạt, nhiều màu sắc, thơm lừng trong 15 phút.',
    whyBeginner:
      'Đây là món nhanh nhất trong danh sách, gần như không thể hỏng, và tận dụng được đồ ăn thừa.',
    onPlatformIngredients: [
      {
        code: 'p02',
        productName: 'Nước tương không gluten',
        recipeQuantity: '1 thìa canh',
        defaultQuantity: 1,
      },
      {
        code: 'p10',
        productName: 'Dầu mè nguyên chất',
        recipeQuantity: '1 thìa canh',
        defaultQuantity: 1,
      },
      {
        code: 'p26',
        productName: 'Mè đen rang',
        recipeQuantity: '1 thìa canh',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '2 chén cơm nguội',
      '1/2 củ cà rốt, 50 g đậu Hà Lan, 50 g bắp hạt',
      '1 thìa canh dầu ăn, tiêu, ngò',
    ],
    prepSteps: [
      'Cơm nguội dùng tay bóp cho tơi hạt.',
      'Cà rốt cắt hạt lựu, luộc sơ cùng đậu Hà Lan và bắp 2 phút, để ráo.',
    ],
    steps: [
      {
        title: 'Chuẩn bị cơm',
        detail:
          'Lấy cơm nguội ra, dùng tay hoặc thìa bóp và tách cho các hạt cơm rời nhau. Nếu cơm quá khô, rưới một chút nước rồi trộn đều.',
      },
      {
        title: 'Xào rau củ',
        detail:
          'Đặt chảo lên bếp ở lửa lớn, cho 1 thìa canh dầu ăn vào. Khi dầu nóng, cho cà rốt, đậu Hà Lan và bắp hạt đã luộc sơ vào xào khoảng 1 phút cho rau củ bóng dầu.',
      },
      {
        title: 'Chiên cơm',
        detail:
          'Cho cơm vào chảo, dùng muôi dàn mỏng cơm ra khắp mặt chảo và để yên khoảng 30 giây cho hạt cơm săn lại, sau đó mới đảo đều. Lặp lại vài lần để cơm khô và tơi.',
      },
      {
        title: 'Nêm gia vị',
        detail:
          'Rưới 1 thìa canh nước tương đều quanh thành chảo (không đổ thẳng vào giữa) để nước tương gặp nhiệt tỏa mùi thơm. Tiếp tục đảo 3–4 phút đến khi cơm có màu vàng nâu nhẹ và các hạt cơm rời nhau.',
      },
      {
        title: 'Hoàn thành',
        detail:
          'Tắt bếp, rưới 1 thìa canh dầu mè, rắc tiêu và trộn đều. Múc cơm ra đĩa, rắc mè đen rang và ngò lên trên. Dùng ngay khi còn nóng.',
      },
    ],
    tips: [
      'Cơm nguội để tủ lạnh qua đêm cho hạt khô, chiên sẽ tơi hơn cơm mới nấu.',
      'Chiên lửa lớn và đảo liên tục để cơm không bị nhão.',
      'Thêm nấm hoặc đậu hũ cắt hạt lựu cho món đầy đặn hơn.',
    ],
    result:
      'Cơm tơi, từng hạt bóng nhẹ, xen kẽ cam, xanh, vàng rất bắt mắt, thơm mùi dầu mè.',
    storage: 'Nên ăn ngay; cơm chiên để lâu sẽ khô và cứng.',
    sourceName: 'Điện Máy Xanh — Vào Bếp',
    sourceUrl:
      'https://www.dienmayxanh.com/vao-bep/cach-lam-com-chien-rau-cu-chay-thom-ngon-don-gian-cho-ngay-10066',
  },
  {
    id: '08',
    slug: 'goi-cuon-chay',
    title: 'Gỏi cuốn chay',
    subtitle: 'Món cuốn tươi mát, đẹp như tranh',
    coverImage: '/blogs/image8.png',
    cookTime: '30 phút',
    difficulty: 'Dễ',
    servings: '3 người',
    tags: ['Dễ cho người mới', 'Món khô'],
    summary:
      'Gỏi cuốn chay là món ăn tươi mát, nhiều rau, nhìn qua lớp bánh tráng trong suốt thấy rõ màu xanh của rau, màu cam của cà rốt và màu vàng của đậu hũ. Chấm cùng nước tương đậu phộng sánh mịn, đây là món ăn chơi hay món chính đều hợp.',
    whyBeginner:
      'Không cần nấu nướng nhiều — chủ yếu là sơ chế và cuốn. Cả nhà có thể cùng ngồi cuốn rất vui.',
    onPlatformIngredients: [
      {
        code: 'p15',
        productName: 'Bún gạo khô',
        recipeQuantity: 'Thay bún tươi nếu cần',
        defaultQuantity: 1,
      },
      {
        code: 'p09',
        productName: 'Tương hột',
        recipeQuantity: '3 thìa canh (làm nước chấm)',
        defaultQuantity: 1,
      },
    ],
    freshIngredients: [
      '1 xấp bánh tráng cuốn, 200 g bún tươi',
      '2 bìa đậu hũ, 1 củ cà rốt, 1 quả dưa leo, xà lách, rau thơm',
      '2 thìa canh đậu phộng rang giã nhỏ, 1 thìa canh đường',
    ],
    prepSteps: [
      'Đậu hũ chiên vàng, cắt thanh dài.',
      'Cà rốt, dưa leo thái sợi; xà lách và rau thơm rửa sạch, để thật ráo nước.',
      'Nếu dùng bún khô, luộc chín, xả lạnh, để ráo.',
    ],
    steps: [
      {
        title: 'Chuẩn bị nguyên liệu cuốn',
        detail:
          'Xếp tất cả nguyên liệu đã sơ chế ra các đĩa riêng: bún, đậu hũ chiên cắt thanh, cà rốt và dưa leo thái sợi, xà lách, rau thơm. Chuẩn bị thêm một tô nước ấm để nhúng bánh tráng và một chiếc thớt hoặc đĩa phẳng để cuốn.',
      },
      {
        title: 'Nhúng bánh tráng',
        detail:
          'Nhúng nhanh từng tấm bánh tráng qua tô nước, khoảng 1–2 giây, rồi trải phẳng lên thớt. Bánh sẽ tiếp tục mềm ra trong lúc bạn xếp nhân.',
      },
      {
        title: 'Xếp nhân',
        detail:
          'Đặt ở phần ba dưới của bánh lần lượt: 1 lá xà lách, một ít rau thơm, một nhúm bún, vài sợi cà rốt và dưa leo, cuối cùng là 2 thanh đậu hũ. Không xếp quá nhiều nhân để cuốn không bị rách.',
      },
      {
        title: 'Cuốn gỏi',
        detail:
          'Gấp mép bánh phía dưới lên phủ kín nhân, gấp tiếp hai mép bên vào trong, rồi cuộn chặt tay từ dưới lên đến hết tấm bánh. Đặt cuốn đã xong lên đĩa, phủ một chiếc khăn ẩm để bánh không bị khô.',
      },
      {
        title: 'Làm nước chấm',
        detail:
          'Cho một chút dầu vào nồi nhỏ, thêm 3 thìa canh tương hột, 1 thìa canh đường và 3 thìa canh nước, khuấy đều ở lửa nhỏ khoảng 2 phút đến khi nước chấm sánh lại. Tắt bếp, đổ ra chén, rắc đậu phộng rang giã nhỏ lên trên. Thêm ớt băm nếu thích ăn cay.',
      },
      {
        title: 'Thưởng thức',
        detail:
          'Bày gỏi cuốn ra đĩa cùng chén nước chấm. Có thể cắt đôi mỗi cuốn để thấy rõ phần nhân nhiều màu bên trong.',
      },
    ],
    tips: [
      'Nhúng bánh tráng thật nhanh, bánh sẽ tự mềm sau vài giây; nhúng lâu dễ rách.',
      'Rau phải ráo nước thì cuốn mới chặt và không bị nhũn.',
      'Cuốn xong phủ khăn ẩm để bánh không bị khô.',
    ],
    result:
      'Những cuốn gỏi tròn đều, trong suốt, thấy rõ màu rau củ bên trong; nước chấm béo bùi, mặn ngọt vừa phải.',
    storage:
      'Nên ăn trong 2–3 giờ sau khi cuốn; không nên để tủ lạnh vì bánh tráng sẽ cứng.',
    note: 'Lưu ý từ Sàn Chay: Nước chấm có đậu phộng — cần ghi rõ cho người dị ứng. Tương hột trên sàn chưa xác định có hành hay không.',
    sourceName: 'Điện Máy Chợ Lớn — Kinh nghiệm hay',
    sourceUrl:
      'https://dienmaycholon.com/kinh-nghiem-mua-sam/huong-dan-lam-goi-cuon-chay',
  },
]

export function findBlogBySlug(slug: string | undefined): VegetarianBlog | undefined {
  if (!slug) return undefined
  return VEGETARIAN_BLOGS.find((b) => b.slug === slug)
}
