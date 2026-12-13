#pragma once
#include <cmath>
namespace gf {
// Frame interval policy, not GPU timings. Hysteresis prevents quality oscillation.
struct FrameGovernor {int tier=0,slow=0,fast=0;float average=0;void reset(){tier=slow=fast=0;average=0;}
 int observe(float ms){if(!std::isfinite(ms)||ms<1||ms>250){slow=fast=0;average=0;return tier;}average=average?average*.9f+ms*.1f:ms;
 if(average>23){if(slow<24)++slow;fast=0;}else if(average<18){if(fast<120)++fast;slow=0;}else{slow=fast=0;}
 if(slow>=24&&tier<3){++tier;slow=fast=0;}else if(fast>=120&&tier>0){--tier;slow=fast=0;}return tier;}
};
}
