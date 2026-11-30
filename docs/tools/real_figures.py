"""Real-data figures for the docs (docs/assets/real/).

Usage (repo root):  python docs/tools/real_figures.py CALIBRATION.h5 IR_VIDEO.mp4 FLY_VIDEO.mp4 RUN_SESSION_DIR
  CALIBRATION.h5   a real calibration (circles, marker points, dense dots, proj_to_cam)
  IR_VIDEO.mp4     a real camera.mp4 recorded with the SAME camera ROI as the calibration (empty arena is best)
  FLY_VIDEO.mp4    a real camera.mp4 with flies
  RUN_SESSION_DIR  a session folder with camera.mp4, stimulus.mp4, overlay_x20.mp4 (e.g. from console_real_screens.py)
Read-only on all inputs; writes PNGs to docs/assets/real/.
"""
import h5py, cv2, numpy as np, glob, os, sys
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.patches import Circle
OUT="docs/assets/real"; os.makedirs(OUT, exist_ok=True)
CAL, IRV, FLYV, SESSION = sys.argv[1:5]
h=h5py.File(CAL,"r"); A=h.attrs
ac=A["arena_center_px"]; ar=A["arena_radius_px"]; cc=A["coating_center_px"]; cr=A["coating_radius_px"]
mm=75.0/ar
cap=cv2.VideoCapture(IRV)
fr=[]; 
for i in range(30):
    ok,f=cap.read(); 
    if ok and i%3==0: fr.append(cv2.cvtColor(f,cv2.COLOR_BGR2GRAY))
ir=np.max(fr,axis=0)
def base(ax,img,title):
    ax.imshow(img,cmap="gray",vmin=0,vmax=255); ax.set_title(title,fontsize=11); ax.set_xticks([]); ax.set_yticks([])
# A: two circles
fig,axs=plt.subplots(1,2,figsize=(13,6.6),gridspec_kw=dict(width_ratios=[1,1]))
base(axs[0],ir,"Real IR camera frame (empty arena, 2048×2048 ROI 260,8)")
for ax in axs:
    ax.add_patch(Circle(ac,ar,fill=False,ec="#2ecc71",lw=1.6,label=f"machined rim  r = {ar:.1f} px = 75.0 mm"))
    ax.add_patch(Circle(cc,cr,fill=False,ec="#ff9800",lw=1.6,ls="--",label=f"coating edge  r = {cr:.1f} px = {cr*mm:.2f} mm"))
    p=h["machined_edge_points"][:]; ax.plot(p[:,0],p[:,1],"o",ms=7,mfc="none",mec="#00e5ff",mew=2,label=f"operator marker points ({len(p)})")
axs[0].legend(loc="lower center",fontsize=8,framealpha=.9)
# zoom on rim near a marker
p=h["machined_edge_points"][:]; px,py=p[0]
base(axs[1],ir,"Zoom on the edge: rim (green) vs coating (orange)")
py=max(py,150); axs[1].set_xlim(px-150,px+150); axs[1].set_ylim(py+150,py-150)
fig.suptitle("Real calibration — the two arena circles",fontsize=13); fig.tight_layout(); fig.savefig(f"{OUT}/real_arena_two_circles.png",dpi=110); plt.close(fig)
# B: dense dots
cd=h["dense_camera_dots"][:]; pd=h["dense_projector_dots"][:]
r=np.hypot(*(cd-cc).T)*mm
fig,axs=plt.subplots(1,2,figsize=(14,6.4))
base(axs[0],ir,f"{len(cd)} dense dots, measured in the camera (real rig)")
s=axs[0].scatter(cd[:,0],cd[:,1],c=r,s=6,cmap="viridis"); axs[0].add_patch(Circle(cc,cr,fill=False,ec="#ff9800",lw=1,ls="--"))
plt.colorbar(s,ax=axs[0],fraction=.04,label="distance from centre (mm)")
axs[1].set_facecolor("black"); axs[1].scatter(pd[:,0],pd[:,1],c=r,s=6,cmap="viridis")
axs[1].add_patch(Circle(A["projector_arena_center"],A["projector_arena_radius"],fill=False,ec="#ff9800",lw=1,ls="--"))
axs[1].set_xlim(0,1280); axs[1].set_ylim(800,0); axs[1].set_aspect("equal"); axs[1].set_title("The same dots in projector pixels (1280×800)",fontsize=11)
fig.suptitle("Real dense registration — every dot is one camera↔projector correspondence",fontsize=13); fig.tight_layout(); fig.savefig(f"{OUT}/real_dense_dots.png",dpi=110); plt.close(fig)
# C: projector grid warped into camera
m=h["proj_to_cam"][:]
fig,ax=plt.subplots(figsize=(7.4,7.4)); base(ax,ir,"Projector pixel grid (every 40 px) drawn in camera space via proj_to_cam")
for x in range(0,1280,40):
    c=m[:,x]; ok=c[:,0]>=0; ax.plot(c[ok,0],c[ok,1],"-",c="#ff4081",lw=.6)
for y in range(0,800,40):
    c=m[y,:]; ok=c[:,0]>=0; ax.plot(c[ok,0],c[ok,1],"-",c="#40c4ff",lw=.6)
ax.add_patch(Circle(cc,cr,fill=False,ec="#ff9800",lw=1.2,ls="--"))
fig.tight_layout(); fig.savefig(f"{OUT}/real_projector_grid_in_camera.png",dpi=110); plt.close(fig)
# D: real flies (legacy Feb-12 recording) — full frame + zooms
L=FLYV
cap=cv2.VideoCapture(L); cap.set(cv2.CAP_PROP_POS_FRAMES,3000); ok,f=cap.read(); g=cv2.cvtColor(f,cv2.COLOR_BGR2GRAY)
bg=cv2.GaussianBlur(g,(0,0),25).astype(float); d=np.clip(bg-g,0,255).astype(np.uint8)
_,th=cv2.threshold(d,25,255,cv2.THRESH_BINARY); n,lab,st,cen=cv2.connectedComponentsWithStats(th)
H,W=g.shape; idx=[i for i in range(1,n) if 60<st[i,4]<3000 and np.hypot(cen[i][0]-W/2,cen[i][1]-H/2)<0.47*W]; idx=sorted(idx,key=lambda i:-st[i,4])[:3]
fig=plt.figure(figsize=(13,5.2)); gs=fig.add_gridspec(1,1+max(1,len(idx)),width_ratios=[2]+[1]*max(1,len(idx)))
ax=fig.add_subplot(gs[0]); base(ax,g,"Real IR frame with flies")
for k,i in enumerate(idx):
    x,y=cen[i]; ax.add_patch(Circle((x,y),45,fill=False,ec="#ffeb3b",lw=1.5)); ax.text(x+55,y,str(k+1),color="#ffeb3b",fontsize=12)
    a=fig.add_subplot(gs[k+1]); a.imshow(g[int(y)-40:int(y)+40,int(x)-40:int(x)+40],cmap="gray",vmin=0,vmax=255,interpolation="nearest"); a.set_title(f"fly {k+1}, 80×80 px ≈ 6×6 mm",fontsize=9); a.set_xticks([]); a.set_yticks([])
fig.tight_layout(); fig.savefig(f"{OUT}/real_flies_ir.png",dpi=110); plt.close(fig)
# E: replay run outputs: overlay + camera/stimulus pair
S=SESSION
c=cv2.VideoCapture(f"{S}/overlay_x20.mp4"); nf=int(c.get(7)); c.set(1,int(nf*0.75)); ok,o=c.read()
if ok: cv2.imwrite(f"{OUT}/real_overlay_frame.png",cv2.resize(o,(900,900)) if o.shape[0]>900 else o)
cam=cv2.VideoCapture(f"{S}/camera.mp4"); stim=cv2.VideoCapture(f"{S}/stimulus.mp4")
cam.set(1,int(cam.get(7)*0.75)); ok1,a=cam.read(); stim.set(1,int(stim.get(7)*0.75)); ok2,b=stim.read()
if ok1 and ok2:
    fig,axs=plt.subplots(1,2,figsize=(12,6)); axs[0].imshow(a[...,::-1]); axs[0].set_title("camera.mp4 (every frame, full resolution)"); axs[1].imshow(b[...,::-1]); axs[1].set_title("stimulus.mp4 (512², camera space)")
    for x in axs: x.set_xticks([]); x.set_yticks([])
    fig.tight_layout(); fig.savefig(f"{OUT}/real_camera_vs_stimulus.png",dpi=100); plt.close(fig)
print("ok", idx, os.listdir(OUT))
