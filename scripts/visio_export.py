"""Native Visio DrawingML package with editable geometry and glued endpoints."""

import math
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from export_diagram import (BLUE, NAVY, INK, EDGE_COLORS,
                            box_layers, node_sites, outline_points, sites_xy, route, sub, text_on,
                            visible_frame_lines, xml_bytes)
from palette import node_fill


V = "http://schemas.microsoft.com/office/visio/2012/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
OPC = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
RELTYPE = "http://schemas.microsoft.com/visio/2010/relationships/"
PX = 96


def root(tag):
    return ET.Element(tag, {"xmlns": V, "xmlns:r": R, "xml:space": "preserve"})


def cell(parent, name, value, formula=None):
    if isinstance(value, float):
        value = format(value, ".14g")
    attrs = {"N": name, "V": value}
    if formula is not None:
        attrs["F"] = formula
    return sub(parent, "Cell", **attrs)


def user_fields(shape, fields):
    section = sub(shape, "Section", N="User")
    for name,value in fields.items():
        row = sub(section, "Row", N="Blockwright"+name)
        cell(row, "Value", value).set("U","STR")


def character(shape, size, left=False, color=INK):
    row = sub(sub(shape,"Section",N="Character"),"Row",IX=0)
    cell(row,"Size",size/PX)
    cell(row,"Color",color)
    p = sub(sub(shape,"Section",N="Paragraph"),"Row",IX=0)
    cell(p,"HorzAlign",0 if left else 1)


def shape_record(shapes, num, kind):
    return sub(shapes,"Shape",ID=num, NameU=f"bw_{kind}_{num}", Type="Shape",
               LineStyle=0, FillStyle=0, TextStyle=0)


def box_record(shapes, num, box, node, ph, sites, container=False, frame_line=None):
    s = shape_record(shapes,num,"node")
    w,h=box["w"]/PX,box["h"]/PX
    cell(s,"PinX",box["x"]/PX+w/2)
    cell(s,"PinY",ph-box["y"]/PX-h/2)
    cell(s,"Width",w); cell(s,"Height",h)
    cell(s,"LocPinX",w/2,"Width/2"); cell(s,"LocPinY",h/2,"Height/2")
    fill = node_fill(node, container=container)
    cell(s,"FillForegnd",fill); cell(s,"FillPattern",1)
    cell(s,"LineColor",NAVY); cell(s,"LineWeight",1.5/PX)
    cell(s,"LinePattern",2 if frame_line == "dashed" else 1)
    cell(s,"VerticalAlign",0 if container else 1)
    if container:
        cell(s,"TopMargin",6/PX)
        cell(s,"LeftMargin",8/PX)
    character(s,16,left=container,color=text_on(fill))
    conns = sub(s,"Section",N="Connection")
    for i,(x,y) in enumerate(map(sites_xy,sites)):
        row=sub(conns,"Row",T="Connection",IX=i)
        cell(row,"X",w*x,f"Width*{x}");cell(row,"Y",h*(1-y),f"Height*{1-y}")
        cell(row,"DirX",0);cell(row,"DirY",0);cell(row,"Type",0)
    geom=sub(s,"Section",N="Geometry",IX=0)
    vertices = outline_points("block" if container else node.get("symbol", "block"))
    for i,(x,y) in enumerate(vertices + vertices[:1],1):
        row=sub(geom,"Row",T="MoveTo" if i==1 else "LineTo",IX=i)
        cell(row,"X",w*x,f"Width*{x}");cell(row,"Y",h*y,f"Height*{y}")
    user_fields(s,{"Id":node["id"]})
    sub(s,"Text").text=node["label"]


def line_record(shapes, connects, num, ids, routed, ph, site_map):
    edge,start,end,sites,path,label = routed
    s=shape_record(shapes,num,"edge")
    pts=[(x/PX,ph-y/PX) for x,y in path]
    (sx,sy),(tx,ty)=pts[0],pts[-1]
    dx,dy=tx-sx,ty-sy
    span=math.hypot(dx,dy)
    angle=math.atan2(dy,dx)
    cos,sin=math.cos(angle),math.sin(angle)
    def local(x,y):
        return ((x-sx)*cos+(y-sy)*sin,-(x-sx)*sin+(y-sy)*cos)
    cell(s,"PinX",(sx+tx)/2,"(BeginX+EndX)/2")
    cell(s,"PinY",(sy+ty)/2,"(BeginY+EndY)/2")
    cell(s,"Width",span,"SQRT((EndX-BeginX)^2+(EndY-BeginY)^2)")
    cell(s,"Height",0)
    cell(s,"LocPinX",span/2,"Width/2");cell(s,"LocPinY",0)
    cell(s,"Angle",angle,"ATAN2(EndY-BeginY,EndX-BeginX)")
    for pos,point,node,site,part in zip(("Begin","End"),(pts[0],pts[-1]),(start,end),sites,(9,12)):
        i=site_map[node].index(site)+1
        ref=f"Sheet.{ids[node]}!Connections."
        formula=f"PAR(PNT({ref}X{i},{ref}Y{i}))"
        cell(s,pos+"X",point[0],formula)
        cell(s,pos+"Y",point[1],formula)
        sub(connects,"Connect",FromSheet=num,FromCell=pos+"X",FromPart=part,
            ToSheet=ids[node],ToCell=f"Connections.X{i}",ToPart=99+i)
    cell(s,"LineColor",EDGE_COLORS.get(edge.get("kind"),BLUE))
    cell(s,"LineWeight",2/PX);cell(s,"LinePattern",1);cell(s,"EndArrow",13)
    if edge.get("direction") == "both":
        cell(s,"BeginArrow",13)
    cell(s,"FillPattern",0)
    if edge.get("label"):
        lx,ly=local(label[0]/PX,ph-label[1]/PX)
        text=edge["label"]
        width=max(25, max(len(line) for line in text.split("\n"))*13+14)/PX
        ht=17*len(text.split("\n"))/PX
        for n,v in [("TxtPinX",lx),("TxtPinY",ly),("TxtWidth",width),("TxtHeight",ht),
                    ("TxtLocPinX",width/2),("TxtLocPinY",ht/2)]:
            cell(s,n,v)
        cell(s,"TxtAngle",-angle,"-Angle")
        cell(s,"TextBkgnd","#ffffff");cell(s,"VerticalAlign",1)
        for n in ("TopMargin","BottomMargin","LeftMargin","RightMargin"):
            cell(s,n,0)
        character(s,13)
    geom=sub(s,"Section",N="Geometry",IX=0)
    cell(geom,"NoFill",1)
    for i, point in enumerate(pts):
        row=sub(geom,"Row",T="MoveTo" if i==0 else "LineTo",IX=i+1)
        x,y=local(*point)
        cell(row,"X",x,"Width" if i==len(pts)-1 else None)
        cell(row,"Y",y)
    user_fields(s,{"Id":edge["id"],"Source":edge["source"],"Target":edge["target"]})
    if edge.get("label"):
        sub(s,"Text").text=edge["label"]


def relationships(items):
    node=ET.Element("Relationships",xmlns=OPC)
    for i,(kind,target) in enumerate(items,1):
        sub(node,"Relationship",Id=f"rId{i}",Type=RELTYPE+kind,Target=target)
    return node


def write_vsdx(model,views,path):
    parts={}
    types=ET.Element("Types",xmlns=CT)
    sub(types,"Default",Extension="rels",ContentType="application/vnd.openxmlformats-package.relationships+xml")
    sub(types,"Default",Extension="xml",ContentType="application/xml")
    def add(name,kind,content):
        sub(types,"Override",PartName="/"+name,ContentType="application/vnd.ms-visio."+kind+"+xml")
        parts[name]=content
    parts["_rels/.rels"]=relationships([("document","visio/document.xml")])
    doc=root("VisioDocument")
    sub(doc,"DocumentSettings",TopPage=0,DefaultLineStyle=0,DefaultFillStyle=0,DefaultTextStyle=0)
    fonts=sub(doc,"FaceNames")
    sub(fonts,"FaceName",NameU="Arial",Name="Arial")
    style=sub(sub(doc,"StyleSheets"),"StyleSheet",ID=0,NameU="No Style",Name="No Style")
    for name in ("EnableLineProps","EnableFillProps","EnableTextProps","LinePattern","FillPattern"):
        cell(style,name,1)
    add("visio/document.xml","drawing.main",doc)
    # Desktop Visio also resolves the drawing-window relationship when opening
    # a file, including when the caller opens it read-only or invisibly.
    windows=root("Windows")
    sub(windows,"Window",ID=0,WindowType="Drawing",ContainerType="Page",Page=0)
    add("visio/windows.xml","windows",windows)
    parts["visio/_rels/document.xml.rels"]=relationships([("pages","pages/pages.xml"),("windows","windows.xml")])
    listing=root("Pages")
    relationships_list=[]
    nodes={n["id"]:n for n in model["nodes"]}
    for number,view in enumerate(views,1):
        ph=view["height"]/PX
        # Visio enforces unique page names. IDs are stable, title is the local name.
        page=sub(listing,"Page",ID=number-1,NameU=f"Page-{number}",Name=view.get("title",view["id"]))
        sheet=sub(page,"PageSheet",LineStyle=0,FillStyle=0,TextStyle=0)
        cell(sheet,"PageWidth",view["width"]/PX);cell(sheet,"PageHeight",ph)
        cell(sheet,"PageScale",1);cell(sheet,"DrawingScale",1)
        user_fields(sheet,{"Id":view["id"]})
        sub(page,"Rel",**{"r:id":f"rId{number}"})
        contents=root("PageContents")
        shapes=sub(contents,"Shapes")
        connects=sub(contents,"Connects")
        routed=list(route(view,model))
        site_map=node_sites(routed)
        # Keep original shape IDs and endpoint references even when paint order changes.
        ids={box["node"]: i for i,box in enumerate(view["boxes"],1)}
        frames, leaves = box_layers(view,nodes)
        frame_ids={box["node"] for box in frames}
        frame_lines = visible_frame_lines(view, nodes)
        for box in frames + leaves:
            uid=box["node"]
            box_record(shapes,ids[uid],box,nodes[uid],ph,site_map.get(uid,[]),uid in frame_ids,frame_lines.get(uid))
        for i,edge in enumerate(routed,len(ids)+1):
            line_record(shapes,connects,i,ids,edge,ph,site_map)
        filename=f"page{number}.xml"
        relationships_list.append(("page",filename))
        add("visio/pages/"+filename,"page",contents)
    parts["visio/pages/_rels/pages.xml.rels"]=relationships(relationships_list)
    add("visio/pages/pages.xml","pages",listing)
    parts["[Content_Types].xml"]=types
    with ZipFile(path,"w",ZIP_DEFLATED) as archive:
        for name,part in parts.items():
            archive.writestr(name,xml_bytes(part))
