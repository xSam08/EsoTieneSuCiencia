"""Two-minute pilot. Each cue owns an interval of the same Blender assembly."""
import os
from pathlib import Path
import subprocess

SCRIPT = (
    "Estás en primera, aceleras un poquito y la moto sigue quieta.",
    "Tienes el clutch apretado. Pero aquí adentro, ¿qué se soltó?",
    "Vamos a desarmarlo en el aire para verlo bien.",
    "Este es un clutch multidisco. Hay dos grupos de piezas.",
    "Un grupo recibe el giro. El otro se lo lleva.",
    "Empecemos por esta pieza de afuera. Se llama campana.",
    "Recibe el giro del motor. ¿Ves esas ranuras del borde?",
    "Por el centro pasa el eje de entrada de la caja.",
    "Ahí encaja el cubo. Si gira el cubo, gira el eje.",
    "Ahora bajemos el primer disco, el de color dorado.",
    "Cada pestaña entra en una ranura de la campana.",
    "Puede deslizarse hacia arriba, pero tiene que girar con ella.",
    "El siguiente es de acero. Mira dónde tiene los dientes.",
    "Van por dentro. Esos dientes encajan en el cubo.",
    "Uno va con la campana. El otro, con el eje.",
    "Seguimos alternando discos de fricción y discos de acero.",
    "Así tenemos varias superficies para transmitir el giro por fricción.",
    "Encima del último disco va el plato de presión.",
    "¿Y quién empuja ese plato contra los discos?",
    "Estos resortes quedan comprimidos y mantienen el conjunto apretado.",
    "Ahora aprieta el clutch. El plato se levanta un poquito.",
    "Exageramos la separación para que veas qué pasa entre los discos.",
    "Los dorados siguen girando, aunque los de acero estén quietos.",
    "Por eso puedes parar en primera sin apagar el motor.",
    "Suelta despacio. Los resortes vuelven a empujar el plato.",
    "Al principio los discos resbalan. La fricción acelera el cubo.",
    "Cuando dejan de resbalar, los dos grupos giran juntos.",
    "Volvamos al semáforo. ¿Qué se soltó al apretar el clutch?",
    "Las pestañas siguieron en su sitio. Los dientes también.",
    "Lo que aflojaste, parce, fue la presión entre los discos.",
)


def effects(shots):
    from engine.sound import Event
    events = []
    for t in (2,4,8.5,11,15.5,17,20,24,27,28):
        shot = shots[int(t)]
        events.append(Event(shot.start+int(shot.count*(t%1)), "air", .68, .22, 1))
    for t in (8.7,10.65,13.45,15.05,15.4,15.75,16.1,16.45,17.45,19,25.6,29):
        shot = shots[int(t)]
        events.append(Event(shot.start+int(shot.count*(t%1)), "strike", .18, .09, 375))
    return sorted(events,key=lambda e:e.frame)


def visuals(folder, shots):
    from PIL import Image
    from engine.motion import WIDTH
    if len(shots) != len(SCRIPT) or shots[-1].stop != 3600:
        raise ValueError("Expected a 120-second clutch take")
    subprocess.run(["blender","-b","--factory-startup","--disable-autoexec","-t","5",
                    "--python-exit-code","1","-P",str(Path(__file__).with_name("pilot_scene.py")),
                    "--",str(folder),str(WIDTH),*(str(s.count) for s in shots)],
                   check=True,env=dict(os.environ,LIBGL_ALWAYS_SOFTWARE="1"))

    def draw(k,p,w,h):
        i = shots[k].start+round(p*(shots[k].count-1))
        with Image.open(folder/f"{i:05}.jpg") as im:
            if im.size != (w,h):
                raise ValueError("Unexpected Blender dimensions")
            return im.convert("RGB")
    return draw
