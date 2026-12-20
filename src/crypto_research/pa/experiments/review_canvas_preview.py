"""测试辅助：把真实内联JS的Canvas指令离屏栅格化；不是浏览器截图。"""
import argparse
from ..paths import OUT as PA_OUT
import json,re
font_path = 'DejaVuSans.ttf'

def color(value,alpha):
    value=value or '#000000';value=value.removeprefix('#')
    if len(value) in (3,4):value=''.join(c*2 for c in value)
    if len(value)==6:value+='ff'
    return tuple(int(value[i:i+2],16) for i in (0,2,4))+(int(int(value[6:8],16)*alpha),)

def draw(commands):
    from PIL import Image, ImageDraw, ImageFont

    image=Image.new('RGBA',(1440,620),'#0b121a');path=[];clip=None;stack=[]
    for method,args,state in commands:
        if method=='beginPath':path=[];continue
        if method=='moveTo':path.append(('M',args));continue
        if method=='lineTo':path.append(('L',args));continue
        if method=='arc':path.append(('A',args));continue
        if method=='rect':path.append(('R',args));continue
        if method=='save':stack.append(clip);continue
        if method=='restore':clip=stack.pop() if stack else None;continue
        if method=='clip':
            if path and path[-1][0]=='R':
                x,y,w,h=path[-1][1];clip=(int(x),int(y),int(x+w),int(y+h))
            continue
        if method not in ('fillRect','strokeRect','fillText','fill','stroke'):continue
        layer=Image.new('RGBA',image.size);pen=ImageDraw.Draw(layer)
        alpha=state.get('alpha');alpha=1 if alpha is None else alpha
        fill=color(state.get('fill'),alpha);stroke=color(state.get('stroke'),alpha);width=max(1,round(state.get('width') or 1))
        if method in ('fillRect','strokeRect'):
            x,y,w,h=args;x1,x2=sorted((x,x+w));y1,y2=sorted((y,y+h))
            if method=='fillRect':pen.rectangle((x1,y1,x2,y2),fill=fill)
            else:pen.rectangle((x1,y1,x2,y2),outline=stroke,width=width)
        elif method=='fillText':
            text,x,y=args[:3];size=int(re.search(r'(\d+)px',state.get('font') or '11px')[1]);font=ImageFont.truetype(font_path,size)
            tw=pen.textlength(text,font=font)
            if state.get('align')=='center':x-=tw/2
            if state.get('align')=='right':x-=tw
            pen.text((x,y-size),text,font=font,fill=fill)
        else:
            line=[]
            for kind,values in path:
                if kind=='M':
                    if len(line)>1:pen.line(line,fill=stroke,width=width,joint='curve')
                    line=[tuple(values)]
                elif kind=='L':line.append(tuple(values))
                elif kind=='A':
                    x,y,r,*_=values;box=(x-r,y-r,x+r,y+r)
                    if method=='fill':pen.ellipse(box,fill=fill)
                    else:pen.ellipse(box,outline=stroke,width=width)
            if len(line)>1:pen.line(line,fill=stroke,width=width,joint='curve')
        if clip:
            crop=layer.crop(clip);image.alpha_composite(crop,(clip[0],clip[1]))
        else:image.alpha_composite(layer)
    return image.convert('RGB')

def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    source=PA_OUT / 'flags_v03/review_v3_interactions.json'
    for name,commands in json.loads(source.read_text()).get('previews',{}).items():
        path=source.parent/f'review_v3_canvas_{name}.png';draw(commands).save(path);print(path.name)


if __name__ == "__main__":
    main()
