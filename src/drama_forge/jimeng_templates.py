"""Built-in reference-sheet templates for the 即梦 export (character turnarounds and empty-set scene plates).

Same section layout the exporter reads from an external template folder (`## 默认`, `## 日`, `## 日·主机位`,
`<<资产风格句>>` / `<<主体段>>` / `<<身份标记>>` placeholders, fixed 【】 blocks copied verbatim), so the
output is identical on every machine. Point DRAMA_FORGE_JIMENG_TEMPLATES at a folder of
cast-character.<medium>.md / cast-scene.<medium>.md files to use other wording instead.
"""

from typing import Dict

_SURFACE = {
    "photoreal": "真实摄影质感：皮肤有毛孔与自然的肤色不均，发丝一缕缕分明，布料看得见织纹和关节处的折痕，金属与皮革的反光随材质粗细变化。",
    "cg3d": "三维动画电影渲染质感：造型圆润、比例略作夸张但前后一致，毛发与织物有细腻的体积和柔和的次表面散射，材质干净不脏乱。",
    "anime2d": "二维动画赛璐璐质感：清晰均匀的线稿，两到三层平涂阴影，配色干净，线条粗细在三格之间保持一致。",
}

_CHARACTER = """## 默认

<<资产风格句>>

<<主体段>>

【交付形态】一张 16:9 横版角色设定图，同一张图里并排三格、宽度大致相等：左格正面全身，中格背面全身，右格 3/4 侧脸半身特写。三格共用一片连续的中性深灰纯色背景（约 #3a3a3c），地面与背景同色，脚下只有贴地的接触阴影。

【三格要求】
- 左格：正面朝向观者，自然站立，头顶到鞋尖完整入画，四周留出空白灰底。面部用不透明的模糊或马赛克盖住，五官不可辨认，发型、脖颈、服装保持清晰。
- 中格：完全背对观者，与左格同一站姿和重心，头顶到鞋尖完整入画。
- 右格：头部转向一侧约 30–45 度的 3/4 侧脸，只画头顶到锁骨，五官清晰；这是全图唯一露出的脸。

【一致性】三格是同一个人：同一套衣服、同一组配饰、同一个发型、同样的体型和配色，每件衣物和随身物在三格里位于身体的同一位置。只画上文写到的衣物和随身物，不加别的东西。画面里只有这一个人。图中不出现任何文字、字母、数字、标签、水印、边框或分隔线。

【光线与质感】三格共用一个来自侧前方、略高于视线的柔和主光，受光面和阴影方向三格一致，暗部保留细节；整体中等反差、低饱和的自然色。{surface}

【标志性身份特征】
<<身份标记>>
以上特征逐条画出、形态与描述一致；左右按角色自己的身体算，所以正面格和背面格里落在画面相反的一侧，高度和相对位置三格一致。
"""

_SCENE = """## 日

<<资产风格句>>

<<主体段>>

【交付形态】一张 16:9 横版的空场景画面，时段按上文（白天、傍晚或夜晚），用来锁定这个空间的结构、陈设、材质和光线。视平线约在成人站立时眼睛的高度，镜头平视，画面能看清主要的墙、门窗、地面和固定家具彼此的位置。

【空间状态】画面里没有人、没有动物、没有正在发生的动作；平时会被人坐、握、占用的位置此刻都空着。只出现这个空间里长期存在的结构和陈设，不加上文没写的大件家具。招牌、屏幕、纸张、包装都是空白表面或纯色块，画面里不出现任何文字、字母、数字或水印。

【光线与质感】光线方向和色温按上文的光线描述，阴影方向全画面一致，亮部保留层次。{surface}

## 日·主机位

<<资产风格句>>

{{{{<<场景名>>}}}}是同一个空间的横版母版：墙面、地面、陈设的材质与颜色、光源方向、色调都以它为准，不新增母版里没有的大件陈设。

<<主体段>>

【交付形态】一张 9:16 竖版的空场景画面，是之后大多数镜头的主机位：镜头平视、略带纵深，画面中下部留出人物站立和走动的空地，前中后景都有可辨认的陈设。

【空间状态】画面里没有人、没有动物；平时会被占用的位置都空着。招牌、屏幕、纸张、包装都是空白表面或纯色块，画面里不出现任何文字、字母、数字或水印。

【光线与质感】与母版同一光源方向和色温，阴影方向全画面一致。{surface}
"""


_ANIMAL = """## 默认

<<资产风格句>>

<<主体段>>

【交付形态】一张 16:9 横版动物设定图，同一张图里并排三格、宽度大致相等：左格正侧面全身，中格正面全身，右格 3/4 角度头部特写。三格共用一片连续的中性深灰纯色背景（约 #3a3a3c），地面与背景同色，脚下只有贴地的接触阴影。

【一致性】三格是同一只动物：同样的体型、毛色或羽色、花纹位置和配饰（项圈、脚环），每处花纹在三格里位于身体的同一位置。不穿人的衣服，不拟人化站立，不加上文没写的配饰。画面里只有这一只动物。图中不出现任何文字、字母、数字、标签、水印、边框或分隔线。

【光线与质感】三格共用一个来自侧前方的柔和主光，阴影方向一致，暗部保留毛发或羽毛的细节。{surface}

【标志性身份特征】
<<身份标记>>
以上特征逐条画出、形态与描述一致，三格里位置一致。
"""


def builtin_template(filename: str) -> str:
    """Text of a built-in template file, e.g. 'cast-character.photoreal.md'; '' if there is none."""
    for medium, surface in _SURFACE.items():
        if filename == f"cast-character.{medium}.md":
            return _CHARACTER.format(surface=surface)
        if filename == f"cast-scene.{medium}.md":
            return _SCENE.format(surface=surface)
        if filename == f"cast-animal.{medium}.md":
            return _ANIMAL.format(surface=surface)
    return ""


BUILTIN_FILES: Dict[str, str] = {
    f"{kind}.{medium}.md": builtin_template(f"{kind}.{medium}.md")
    for kind in ("cast-character", "cast-scene", "cast-animal")
    for medium in _SURFACE
}
