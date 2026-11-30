import ast
import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Tree

# 1. Cargar tu archivo completo
df = pd.read_csv("data/eventos_fixed.csv")

# 2. Separar cada tag en su propia fila para que sume 1 por cada tag
def parse_tags(val):
    if isinstance(val, str) and val.strip():
        try:
            parsed = ast.literal_eval(val)
            return parsed if len(parsed) > 0 else ["Sin tag"]
        except Exception:
            return [val.strip()]
    return ["Sin tag"]

df["tags_list"] = df["tags"].apply(parse_tags)
df_exploded = df.explode("tags_list").rename(columns={"tags_list": "tag"})
df_exploded["tag"] = df_exploded["tag"].astype(str).str.strip()

# Limpiar posibles nulos en eventName o subEventName
df_exploded["eventName"] = df_exploded["eventName"].fillna("Sin evento").astype(str)
df_exploded["subEventName"] = df_exploded["subEventName"].fillna("Sin subevento").astype(str)

# 3. Agrupar y contar por cada nivel
counts = (
    df_exploded.groupby(["eventName", "subEventName", "tag"])
    .size()
    .reset_index(name="count")
    .sort_values("count", ascending=False)
)

# 4. Construir la estructura jerárquica JSON para el árbol
total_registros = int(counts["count"].sum())
eventos_children = []

for ev, df_ev in counts.groupby("eventName", sort=False):
    ev_total = int(df_ev["count"].sum())
    subeventos_children = []

    for sub, df_sub in df_ev.groupby("subEventName", sort=False):
        sub_total = int(df_sub["count"].sum())
        tags_children = [
            {
                "name": f"{row['tag']} ({int(row['count'])})",
                "value": int(row["count"]),
            }
            for _, row in df_sub.iterrows()
        ]
        subeventos_children.append(
            {
                "name": f"{sub} ({sub_total})",
                "value": sub_total,
                "children": tags_children,
                # collapsed=True hace que los tags empiecen plegados para que el gráfico abra limpio;
                # al hacer clic en un subevento se despliegan sus tags
                "collapsed": True,
            }
        )

    eventos_children.append(
        {
            "name": f"{ev} ({ev_total})",
            "value": ev_total,
            "children": subeventos_children,
            "collapsed": False,
        }
    )

tree_data = [
    {
        "name": f"Todos los eventos ({total_registros})",
        "value": total_registros,
        "children": eventos_children,
    }
]

# 5. Configurar el árbol interactivo en orientación vertical (TB = Top-to-Bottom)
tree = (
    Tree(init_opts=opts.InitOpts(width="100%", height="900px", page_title="Árbol de Eventos"))
    .add(
        series_name="Eventos",
        data=tree_data,
        orient="TB",  # Arriba hacia abajo ("LR" para izquierda a derecha)
        pos_top="8%",
        pos_bottom="12%",
        pos_left="5%",
        pos_right="5%",
        symbol="roundRect",
        symbol_size=12,
        initial_tree_depth=2,
        is_roam=True,
        label_opts=opts.LabelOpts(
            position="top",
            vertical_align="middle",
            horizontal_align="center",
            font_size=10,
        ),
        collapse_interval=0,
    )
    .set_global_opts(
        title_opts=opts.TitleOpts(
            title="Árbol interactivo: EventName → SubEventName → Tag",
            subtitle="Haz clic en un nodo para expandir/colapsar sus ramas | Usa la rueda del ratón para zoom",
        ),
        tooltip_opts=opts.TooltipOpts(trigger="item", trigger_on="mousemove"),
    )
)

# 6. Guardar como HTML
output_file = "arbol_eventos_interactivo.html"
tree.render(output_file)
print(f"Gráfico guardado en: {output_file}")