/* Offline touch and rendering regression test. No samples are embedded in the app. */
#include <lvgl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include "tt_perf_data.h"
LV_FONT_DECLARE(ui_font_FontTypoderSize20)
LV_FONT_DECLARE(ui_font_FontTypoderSize24)
LV_FONT_DECLARE(ui_font_FontTypoderSize56)
static bool connected = true;
static bool elm327_ble_is_connected(void) {return connected;}
static tt_perf_data_t inputs = {224, 100, 124, 12, -3, 2, 3480, 42};
tt_perf_data_t tt_perf_read(void){return inputs;}
static lv_obj_t *ui_ScreenPageOilPressure, *ui_ScreenPageEasterEgg, **target;
#define _ui_screen_change(p,...) (target=(p))
#define TT_PERF_HOST
#include "tt_performance.c"

static lv_color_t pixels[360*360],buf[360*40];
static void flush(lv_disp_drv_t *d,const lv_area_t *a,lv_color_t *c){
    for(int y=a->y1;y<=a->y2;y++)for(int x=a->x1;x<=a->x2;x++)pixels[y*360+x]=*c++;
    lv_disp_flush_ready(d);
}
static int px,py,down;
static void readcb(lv_indev_drv_t *d,lv_indev_data_t *data){
    data->state=down?LV_INDEV_STATE_PRESSED:LV_INDEV_STATE_RELEASED;
    data->point.x=px;data->point.y=py;
}
static void sample(int x,int y,int state,int loops){
    px=x;py=y;down=state;
    while(loops-->0){lv_tick_inc(35);lv_timer_handler();}
}
static void tap(int x){sample(x,136,1,2);sample(x,136,0,6);}
static void snapshot(const char *file){
    lv_refr_now(NULL);
    FILE *fp=fopen(file,"wb");
    for(int i=0;i<360*360;i++){
        lv_color32_t c={.full=lv_color_to32(pixels[i])};
        int x=(i%360)*2-359,y=(i/360)*2-359; if(x*x+y*y>360*360)c.full=0;
        fputc(c.ch.red,fp);fputc(c.ch.green,fp);fputc(c.ch.blue,fp);
    }
    fclose(fp);
}
#define expect(l,s) assert(strcmp(lv_label_get_text(l),s)==0)
int main(void){
    setbuf(stdout,NULL);lv_init();
    lv_disp_draw_buf_t b;lv_disp_draw_buf_init(&b,buf,NULL,360*40);
    lv_disp_drv_t d;lv_disp_drv_init(&d);d.hor_res=d.ver_res=360;d.draw_buf=&b;d.flush_cb=flush;
    lv_disp_t *display=lv_disp_drv_register(&d);
    lv_disp_set_theme(display,lv_theme_default_init(display,lv_palette_main(LV_PALETTE_BLUE),lv_palette_main(LV_PALETTE_RED),false,LV_FONT_DEFAULT));
    lv_indev_drv_t ind;lv_indev_drv_init(&ind);ind.type=LV_INDEV_TYPE_POINTER;ind.read_cb=readcb;lv_indev_drv_register(&ind);
    ui_ScreenPagePerformance_screen_init();
    lv_scr_load(ui_ScreenPagePerformance);sample(0,0,0,8);snapshot("boost.raw");
    expect(hero,"1.24");expect(number[2],"224");expect(number[3],"100");
    tap(180);snapshot("ignition.raw");expect(hero,"+12");expect(number[2],"-3");expect(number[3],"+2");
    inputs.spark=-64; inputs.stft=-100; inputs.ltft=99; inputs.rpm=16384; inputs.iat=-40;
    tt_performance_update();snapshot("range.raw");expect(hero,"-64");
    inputs.boost=-52;inputs.map=48;inputs.rpm=834;inputs.iat=37;
    tap(185);snapshot("vacuum.raw");expect(hero,"-0.52");
    inputs.boost=0;inputs.map=100;tt_performance_update();expect(hero,"0.00");
    inputs.boost=inputs.map=TT_PERF_NA;tt_performance_update();expect(hero,"--");expect(number[3],"100");
    connected=false;tt_performance_update();snapshot("offline.raw");expect(unit,"NO SIGNAL");
    for(int i=0;i<4;i++)expect(number[i],"--");
    sample(90,160,1,2);sample(170,160,1,2);sample(210,160,0,4);
    assert(!timing && target==&ui_ScreenPageOilPressure);
    sample(230,120,1,2);sample(160,120,1,2);sample(80,120,0,4);
    assert(!timing && target==&ui_ScreenPageEasterEgg);
    puts("PASS: BOOST, IGNITION, vacuum, zero, partial data, disconnect, taps and both swipes");
}
