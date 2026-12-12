// SPDX-License-Identifier: GPL-3.0-or-later
#include "client_api.hpp"
#include "renderer.hpp"
#include "space_voyages_api.h"
#include "diagnostic_pilot.hpp"
#include "diagnostic_scene_control.hpp"
#include "input_adapter.hpp"
#include "travel_policy.hpp"
#include "flight_presentation.hpp"
#include "disc_binding.hpp"
#include "boarding_timeline.hpp"
#include "scene_audio_sdk.hpp"
#include "destination_client.hpp"
#include "garage_provider.hpp"
#include "ship_identity.hpp"
#include "ship_registry.hpp"
#include "native_ship_menus.hpp"
#include "sdk_services.hpp"
#include "ship_preference.hpp"
#include "asset_preparation.hpp"
#include "asset_inventory.hpp"
#ifdef SPACE_VOYAGES_STOCK_CLIENT
#include "official_assets.hpp"
#include "official_renderer.hpp"
#include "official_travel.hpp"
#endif
#include <array>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <memory>
#include <optional>
#include <stdexcept>
#include <chrono>
#include <cstdlib>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <dlfcn.h>
#endif
namespace {
using namespace spacevoyages;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
OfficialTravel::NativeTravel original_travel{},original_init_transition{};
void start_native_travel(int target);
#else
using Transition=void(*)();Transition original{},original_initialize{};
#endif
using SaveData=int(*)(int,int);SaveData original_save{};
struct FlagScope {
 bool& flag;bool previous;
 explicit FlagScope(bool& value):flag(value),previous(value){flag=true;}
 ~FlagScope(){flag=previous;}
};
std::filesystem::path library_assets(){
#ifdef _WIN32
 HMODULE module{};if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,reinterpret_cast<LPCWSTR>(&library_assets),&module))return {};
 wchar_t path[32768]{};if(!GetModuleFileNameW(module,path,32768))return {};
 return std::filesystem::path(path).parent_path().parent_path().parent_path()/"assets";
#else
 Dl_info info{};if(!dladdr(reinterpret_cast<void*>(&library_assets),&info))return {};
 return std::filesystem::path(info.dli_fname).parent_path().parent_path().parent_path()/"assets";
#endif
}
struct Listener {space_voyages_listener_v1 fn{};void* user{};unsigned token{};};
SceneAssets locally_prepared_assets(const ClientApi* api,openrac_mod* mod,const disc::Binding& binding
#ifdef SPACE_VOYAGES_STOCK_CLIENT
 ,OfficialAssets& native_assets
#endif
 ){
 const SdkServices sdk(api,mod);
 AssetPreparationRequest request;
 const char* configured=api->setting_string(mod,"assets_directory");
 if(configured&&configured[0])request.configured_assets=std::filesystem::u8path(configured);
 request.bundled_assets=library_assets();request.region=binding.version;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
 if(request.bundled_assets.empty())throw std::runtime_error("Cannot locate the installed Space Voyages plugin folder");
#endif
 if(api->data_dir){const char* path=api->data_dir(mod);if(path&&path[0])request.cache_root=std::filesystem::u8path(path)/"scene-assets";}
 std::array<char,32768> game_directory{};
 if(sdk.game_data_dir("rac1",game_directory.data(),unsigned(game_directory.size()))>0)
  request.game_data=std::filesystem::u8path(game_directory.data());
 const auto arguments=process_arguments();
 if(request.game_data.empty())request.game_data=command_line_path(arguments,"--data");
 request.exported_levels=command_line_path(arguments,"--levels");
 request.helper=request.bundled_assets.parent_path()/"tools/windows-x86_64/space-voyages-assets.exe";
 api->log(mod,OPENRAC_LOG_INFO,"Resolving scene resources from this PC's original game data; first preparation may take a few minutes");
 std::optional<SceneAssets> validated;
 const auto root=prepare_assets(request,run_asset_preparation,[&](const std::filesystem::path& candidate,bool generated){
  if(generated&&!verify_asset_inventory(candidate))return false;
  try{validated=SceneAssets::read(candidate);return true;}
  catch(const std::bad_alloc&){throw;}
  catch(const std::exception&){return false;}
 });
#ifdef SPACE_VOYAGES_STOCK_CLIENT
 if(!validated->full_galaxy)throw std::runtime_error("The stock client requires a complete regional asset cache");
 native_assets=prepare_official_assets(root,request.bundled_assets.parent_path(),request.cache_root,
                                      request.helper,request.region);
#else
 (void)root;
#endif
 // Move the validated payload into Session: no second parse or duplicate asset
 // allocation after the cache/format/integrity checks have already succeeded.
 return std::move(validated.value());
}
struct Session {
 const ClientApi* api;openrac_mod* mod;const disc::Binding& binding;SceneAssets assets;SceneRenderer renderer;
 VoyageController voyage;DestinationClient destination;GarageProvider garage;
 SdkServices sdk;ShipPreference preference;
 std::array<Listener,16> listeners{};unsigned next_token=1;
 SceneAudioSdk audio_sdk;SceneAudio audio;bool audio_enabled{},audio_started{};
 DiagnosticPilot diagnostics;
 DiagnosticSceneControl diagnostic_scene;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
 std::unique_ptr<OfficialTravel> official_travel;
 std::unique_ptr<OfficialRenderer> official_renderer;
 std::unique_ptr<OfficialAudio> official_audio;
 std::uint64_t arrival_serial{},destruction_serial{},menu_serial{};
#endif
 bool armed{},in_scene{},paused{},trace{},direct_vertical{},engine_flames{},preparing_departure{},preserving_ship{},timing_fallback_logged{},fade_fallback_logged{};int origin=-1,ship=531;
 bool boarding_exterior_sought{},boarding_tail_finished{};
 unsigned frames{},scene_ticks{};int entered=-1;std::string error;
 std::chrono::steady_clock::time_point previous_tick{};
 double frame_ms{},frame_max_ms{},draw_ms{},draw_max_ms{};unsigned timed_frames{},timed_draws{};
 FlightState previous_visual{};float previous_entry{},previous_approach{};
 double previous_scene_seconds{};
 ShipDamageState previous_damage{};
 Phase previous_visual_phase=Phase::Ground;
 bool arrival_presented{};
 bool map_available{},map_requested{},map_backdrop_presented{},map_open{},last_select{};
 std::uint16_t resume_buttons{},last_scene_buttons{};
 ShipPauseMenu ship_menu;
 ShipRegistry ship_registry;
 std::uint32_t custom_ship_token{};
 enum class ShipPage {Closed, Boarding, Flight};
 ShipPage ship_page{};
 int ship_page_id=-1;
 bool native_menu_running{},ship_page_requested{},ship_page_ready{},ship_page_back{},ship_page_depart{};
 std::array<ShipIdentity,ship_profiles.size()+ShipRegistry::capacity> ship_page_choices{};
 std::array<std::uint32_t,ship_profiles.size()+ShipRegistry::capacity> ship_page_tokens{};
 unsigned ship_page_count{};
 int waypoint=-1;
 int last_prompt_candidate=-2;Phase last_prompt_phase=Phase::Ground;
 bool diagnostic_subtractive_blend{};
 ShipIdentity identity=ShipIdentity::Green;
 bool awaiting_fleet{};int awaiting_fleet_origin=-1;
 DestinationRoute entered_route{};bool native_only_departure{};int native_only_origin=-1;
 DestinationRoute progress_origin{};
 explicit Session(const ClientApi* a,openrac_mod* m,const disc::Binding& selected,SceneAssets data):api(a),mod(m),binding(selected),assets(std::move(data)),renderer(assets),voyage(assets.full_galaxy?galaxy_catalog().data():prototype_catalog().data(),assets.full_galaxy?galaxy_catalog().size():prototype_catalog().size()),destination(a,m),garage(!std::strcmp(selected.version,"pal")?GarageRegion::Pal:GarageRegion::Ntsc),sdk(a,m){
  trace=api->setting_bool(mod,"trace")!=0;direct_vertical=api->setting_bool(mod,"direct_vertical")!=0;
  diagnostic_scene=DiagnosticSceneControl::from_environment(trace);
#ifdef _WIN32
  char poisoned[2]{};
  diagnostic_subtractive_blend=trace&&GetEnvironmentVariableA("SPACE_VOYAGES_QA_SUBTRACTIVE_BLEND",poisoned,sizeof poisoned)==1&&poisoned[0]=='1';
#else
  const auto* poisoned=std::getenv("SPACE_VOYAGES_QA_SUBTRACTIVE_BLEND");
  diagnostic_subtractive_blend=trace&&poisoned&&std::strcmp(poisoned,"1")==0;
#endif
  audio_sdk={api,mod};
  garage.bind_loaded();
  audio_enabled=assets.audio_available;
  if(!assets.audio_available)log("Scene-audio resources absent; legacy asset pack has no space soundtrack or effects");
  engine_flames=api->setting_bool(mod,"engine_flames")!=0;
  configure_asteroids();
  const bool damage=api->setting_bool(mod,"asteroid_damage")&&api->setting_bool(mod,"asteroid_contacts")&&voyage.asteroid_layout()&&!assets.health_meter.indices.empty();
  voyage.set_asteroid_damage(damage);
  if(damage)log("Scene-local ship damage enabled; native radar health arc and local-space respawn");
  if(api->setting_bool(mod,"ship_weapons")&&assets.has(assets.projectile_effects.bolt_asset_id))voyage.set_combat_assets(assets.combat);
 }
#ifdef SPACE_VOYAGES_STOCK_CLIENT
 ~Session(){audio.close();}
 void configure_official(OfficialAssets resources){
  official_travel=std::make_unique<OfficialTravel>(api,mod,binding);
  official_renderer=std::make_unique<OfficialRenderer>(api,mod,assets,ship_registry);
  official_renderer->configure(resources.plugin_root,resources.prefix);
  official_audio=std::make_unique<OfficialAudio>(api,mod);
  official_audio->configure(assets.audio,std::move(resources.audio),resources.music);
 }
#endif
 bool supports_ship(ShipIdentity selected)const noexcept{
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  if(official_renderer)return official_renderer->supports_ship(selected);
#endif
  return renderer.supports_ship(selected);
 }
 void configure_asteroids(){
  if(!assets.full_galaxy||!api->setting_bool(mod,"asteroids_enabled"))return;
  const auto present=[&](const std::string& id){for(const auto& mesh:assets.meshes)if(mesh.id==id||mesh.id.find(id+"_part")==0)return true;return false;};
  if(!present("asteroid_0")||!present("asteroid_1")){log("Original asteroid resources absent; ordinary free flight retained");return;}
  auto layout=build_asteroid_layout(voyage.catalog_data(),voyage.catalog_count());
  if(!layout.complete()){log("Asteroid field geometry unavailable; ordinary free flight retained");return;}
  voyage.set_asteroids(std::move(layout),api->setting_bool(mod,"asteroid_contacts")!=0);
  log("Original Gemlik asteroids enabled: fixed fields and protected planetary transitions");
 }
 template<class T>T read(unsigned at)const{T v{};if(at>=0x10000&&at<=0x2000000-sizeof(T))std::memcpy(&v,api->memory+at,sizeof v);return v;}
 template<class T>void write(unsigned at,T v){if(at>=0x10000&&at<=0x2000000-sizeof(T))std::memcpy(api->memory+at,&v,sizeof v);}
 unsigned address(disc::NativeAddress at)const{return disc::resolve(at,api->relocate_data,api->relocate_level_data);}
 unsigned shared_ship()const{return address(binding.shared_ship);}
 void log(const char* s)const{api->log(mod,OPENRAC_LOG_INFO,s);}
 std::array<bool,19> native_coordinates()const{std::array<bool,19> out{};for(unsigned i=0;i<out.size();++i)out[i]=read<unsigned char>(address(binding.coordinates)+i)!=0;return out;}
 std::array<std::uint8_t,19> native_visits()const{return read<std::array<std::uint8_t,19>>(address(binding.visits));}
 std::array<bool,19> coordinates()const{
  // A custom world's native template flags are local simulation state, not
  // campaign progress. A failed Home query supplies no fallback RAM flags.
  return progress_origin.variant==DestinationVariant::VeldinGarage?
      garage.campaign_observation().coordinates:native_coordinates();
 }
 std::array<std::uint8_t,19> visits()const{
  return progress_origin.variant==DestinationVariant::VeldinGarage?
      garage.campaign_observation().visits:native_visits();
 }
 bool timing_supported(){
  if(disc::native_sixty_hz(read<float>(address(binding.frame_scale)),read<float>(address(binding.frame_scale_squared)),read<float>(address(binding.frame_time))))return true;
  if(!timing_fallback_logged){api->log(mod,OPENRAC_LOG_WARN,"Active game timing is not the supported native60Hz mode; original ship travel retained");timing_fallback_logged=true;}
  return false;
 }
 bool origin_supported(int id)const{return find_destination(voyage.catalog_data(),voyage.catalog_count(),id)!=nullptr;}
 bool refresh_routes(DestinationRoute* observed_origin=nullptr,bool* waiting_provider=nullptr){
  if(waiting_provider)*waiting_provider=false;
  progress_origin={};
  DestinationRoute current{api->loaded_level(),DestinationVariant::Campaign};std::uint32_t generation{};
  if(destination.supported()){
   if(!destination.current(current,&generation)){voyage.set_route_availability({});return false;}
  }else if(api->play_status){openrac_play_status state{};state.size=sizeof state;if(api->play_status(&state)==OPENRAC_HOOK_OK)generation=state.loads;}
  garage.poll(generation);const auto& fleet=garage.observation();openrac_destination home{};
  // A present provider makes native531 ambiguous: it may be the Original's
  // hidden controller rather than Green. Missing/stale ownership must never
  // be treated as if no provider existed, on either SDK13 or SDK14.
  if(garage.bound()&&!fleet.ready){if(waiting_provider)*waiting_provider=true;voyage.set_route_availability({});return false;}
  const auto campaign_status=garage.poll_campaign(generation);
  const bool canonical_ready=campaign_status==CampaignReadStatus::Ready||campaign_status==CampaignReadStatus::Inactive;
  const bool home_ready=!std::strcmp(binding.version,"pal")&&fleet.ready&&canonical_ready&&
      destination.lookup({18,DestinationVariant::VeldinGarage},home);
  voyage.set_route_availability({home_ready});
  // The older bridge can continue campaign travel, but cannot name or mount
  // a logical Home destination safely. Leave that trip to the native provider.
  if(!destination.supported()&&fleet.active)return false;
  if(current.variant==DestinationVariant::VeldinGarage){
   if(!home_ready||!fleet.active||campaign_status!=CampaignReadStatus::Ready){
    if(waiting_provider&&fleet.active&&campaign_status==CampaignReadStatus::NotReady)*waiting_provider=true;
    return false;
   }
  }
  progress_origin=current;
  if(observed_origin)*observed_origin=current;return current.valid();
 }
 void retain_native_departure(int current,const char* reason){
  awaiting_fleet=false;awaiting_fleet_origin=-1;
  destination.cancel();armed=false;entered=-1;entered_route={};arrival_presented=false;
  boarding_exterior_sought=boarding_tail_finished=false;voyage.cancel();
  native_only_departure=true;native_only_origin=current;log(reason);event();
 }
 const ShipProfile* boarding_profile()const{
  const auto& fleet=garage.observation();if(garage.bound()&&!fleet.ready)return nullptr;
  const auto actual=read<unsigned short>(read<unsigned>(shared_ship())+0xa6);
  const auto selected=fleet.ready?ship_identity_from_stable_id(static_cast<std::uint32_t>(fleet.selected_ship)):ship_identity_from_native_class(actual);
  const auto* profile=selected?ship_profile(*selected):nullptr;
  if(!profile||!compatible_boarding_actor(profile->identity,actual))return nullptr;
  if(profile->identity==ShipIdentity::Original&&
     (!assets.original_ship.available||!assets.original_ship.cockpit_available))return nullptr;
  return profile;
 }
 ShipMask owned_ships()const{
  // An active garage service owns both its persistent selection and the
  // ground actors. The read-only bridge cannot change that selection here.
  if(garage.bound())return ship_bit(identity);
  const auto flags=address(binding.coordinates);
  const auto items=address(binding.special_items);
  const auto owned=campaign_ship_mask(voyage.boarded_ship(),read<std::uint8_t>(flags+3)!=0,
      read<std::uint8_t>(flags+8)!=0,read<std::uint8_t>(items+0x2a)!=0,
      read<std::uint8_t>(flags+14)!=0,read<std::uint8_t>(items+0x66)!=0);
  auto available=ship_bit(identity);
  for(const auto& profile:ship_profiles)
   if((owned&ship_bit(profile.identity))&&supports_ship(profile.identity))
    available|=ship_bit(profile.identity);
  return available;
 }
 ShipMask selectable_ships()const{
  return voyage.phase()==Phase::FreeFlight&&!voyage.ship_damage().destroyed?owned_ships():0;
 }
 void load_preference(){
  preference.reset();if(!sdk.save_data_supported())return;
  ShipPreference::Bytes bytes{};const int size=sdk.read_save(bytes.data(),std::uint32_t(bytes.size()));
  if(size<0){preference.read(nullptr,1);log("Ship preference could not be read; preserving its saved data");}
  else if(!preference.read(bytes.data(),std::size_t(size)))log("Ship preference unavailable or newer than this mod; native ownership retained");
 }
 void save_preference(){
  if(sdk.save_data_supported()&&preference.writable()){
   const auto bytes=preference.bytes();
   if(!sdk.write_save(bytes.data(),std::uint32_t(bytes.size())))log("Could not update the official per-save ship preference");
  }
 }
 HudLanguage language()const{return sdk.language(hud_language_from_game(read<int>(address(binding.game_language))));}
 void select_ship(ShipIdentity selected){
  if(ship_registry.in_callback()||!(selectable_ships()&ship_bit(selected))||
     (selected==identity&&!custom_ship_token)||(selected!=identity&&!voyage.select_ship(selected)))return;
  const auto* previous=ship_registry.find(custom_ship_token);
  custom_ship_token=0;
  identity=selected;
  ship=ship_profile(selected)->native_carrier_class;
  preference.select(selected,owned_ships());save_preference();
  if(previous)ship_registry.notify(*previous,SPACE_VOYAGES_SHIP_DESELECTED,ship_context());
  if(trace){
   char message[96];std::snprintf(message,sizeof message,"Pause selected ship: carrier=%d",ship);log(message);
  }
 }
 space_voyages_ship_context_v1 ship_context()const{
  return {sizeof(space_voyages_ship_context_v1),unsigned(voyage.phase()),owned_ships(),unsigned(identity),custom_ship_token,voyage.origin(),voyage.target_level()};
 }
 bool ship_registry_busy()const{
  return in_scene||armed||native_menu_running||preparing_departure||preserving_ship||map_open||
      ship_page_requested||renderer.initialized()||voyage.phase()!=Phase::Ground;
 }
 int select_custom_ship(std::uint32_t token){
  if(ship_registry.in_callback())return SPACE_VOYAGES_SHIP_BUSY;
  if(voyage.phase()!=Phase::FreeFlight||voyage.ship_damage().destroyed)return SPACE_VOYAGES_SHIP_UNAVAILABLE;
  if(!token){select_ship(identity);return SPACE_VOYAGES_SHIP_OK;}
  const auto* selected=ship_registry.find(token);if(!selected)return SPACE_VOYAGES_SHIP_NOT_FOUND;
  if(!supports_ship(selected->base)||!ship_registry.allowed(*selected,ship_context()))return SPACE_VOYAGES_SHIP_UNAVAILABLE;
  if(custom_ship_token==token)return SPACE_VOYAGES_SHIP_OK;
  if(!ship_registry.accept(*selected,ship_context()))return SPACE_VOYAGES_SHIP_UNAVAILABLE;
  if(selected->base!=identity&&!voyage.select_ship(selected->base))return SPACE_VOYAGES_SHIP_UNAVAILABLE;
  const auto* previous=ship_registry.find(custom_ship_token);
  identity=selected->base;ship=ship_profile(identity)->native_carrier_class;custom_ship_token=token;
  // Only the canonical preference belongs in the existing save-data ABI.
  // Providers can persist their own stable ID and restore it during freeflight.
  preference.select(identity,owned_ships());save_preference();
  const auto context=ship_context();
  if(previous)ship_registry.notify(*previous,SPACE_VOYAGES_SHIP_DESELECTED,context);
  ship_registry.notify(*selected,SPACE_VOYAGES_SHIP_SELECTED,context);
  return SPACE_VOYAGES_SHIP_OK;
 }
 void validate_custom_ship(bool ended=false){
  const auto* selected=ship_registry.find(custom_ship_token);
  if(!selected){custom_ship_token=0;return;}
  if(!ended&&selected->base==identity&&ship_registry.allowed(*selected,ship_context()))return;
  custom_ship_token=0;
  ship_registry.notify(*selected,ended?SPACE_VOYAGES_SHIP_DESELECTED:SPACE_VOYAGES_SHIP_GATE_CLOSED,ship_context());
 }
 void refresh_custom_menu(){
  ship_menu.custom_count=0;ship_menu.active_custom=custom_ship_token;
  if(!selectable_ships())return;
  const auto context=ship_context();
  for(const auto& selected:ship_registry.entries())if(selected.token&&supports_ship(selected.base)&&ship_registry.allowed(selected,context)){
   ship_menu.custom[ship_menu.custom_count++]={selected.token,selected.base,language()==HudLanguage::Italian?selected.name_it:selected.name_en};
  }
  if(ship_menu.custom_cursor){bool found=false;for(std::size_t i=0;i<ship_menu.custom_count;++i)found=found||ship_menu.custom[i].token==ship_menu.custom_cursor;if(!found)ship_menu.open(identity,custom_ship_token);}
 }
 void show_ship_page(int page){
  const auto lang=language();
  const bool italian=lang==HudLanguage::Italian;
  std::array<std::string,ship_profiles.size()+ShipRegistry::capacity> labels;
  std::array<openrac_ui_item,ship_profiles.size()+ShipRegistry::capacity> rows{};
  const char* title=italian?"Navicelle":"Ships";
  const char* footer[2]{};
  unsigned count=0, footer_count=0;
  if(ship_page==ShipPage::Boarding){
   title=italian?"Pronto a partire?":"Ready for takeoff?";
   labels[count++]=italian?OPENRAC_UI_CROSS " Parti":OPENRAC_UI_CROSS " Depart";
   labels[count++]=italian?OPENRAC_UI_TRIANGLE " Scendi":OPENRAC_UI_TRIANGLE " Disembark";
  }else if(ship_page==ShipPage::Flight){
   const auto available=selectable_ships();
   const auto captions=ship_pause_text(lang);
   footer[footer_count++]=captions.select.data();
   footer[footer_count++]=captions.resume.data();
   for(const auto& profile:ship_profiles){
    if(!(available&ship_bit(profile.identity)))continue;
    ship_page_choices[count]=profile.identity;
    ship_page_tokens[count]=0;
    labels[count]=ship_name(profile.identity,lang);
    if(identity==profile.identity&&!custom_ship_token)labels[count]+="  "+std::string(italian?"(In uso)":"(Equipped)");
    ++count;
   }
   refresh_custom_menu();
   for(std::size_t i=0;i<ship_menu.custom_count;++i){const auto& selected=ship_menu.custom[i];
    ship_page_choices[count]=selected.base;ship_page_tokens[count]=selected.token;labels[count]=selected.name;
    if(selected.token==custom_ship_token)labels[count]+="  "+std::string(italian?"(In uso)":"(Equipped)");
    ++count;
   }
  }else{
   title="Space Voyages";
   labels[count++]=italian?"Disponibile durante il volo.":"Available during spaceflight.";
  }
  for(unsigned i=0;i<count;++i){
   rows[i].kind=ship_page==ShipPage::Closed || (ship_page==ShipPage::Boarding && i!=0)?OPENRAC_UI_TEXT:OPENRAC_UI_BUTTON;
   rows[i].label=labels[i].c_str();
  }
  ship_page_count=count;
  const openrac_ui_content content{sizeof content,title,rows.data(),count,nullptr,0};
  api->ui_set(mod,page,&content);
 }
 void ship_page_event(int page,const openrac_ui_event& event){
  if(event.kind==OPENRAC_UI_SHOW){
   show_ship_page(page);
   return;
  }
  if(event.kind==OPENRAC_UI_BACK && ship_page==ShipPage::Closed){
   api->ui_open(mod,OPENRAC_UI_GO_BACK);
   return;
  }
  if(!ship_page_ready)return;
  if(event.kind==OPENRAC_UI_BACK)ship_page_back=true;
  if(event.kind!=OPENRAC_UI_CHOOSE||ship_page_back)return;
  if(ship_page==ShipPage::Boarding&&event.item==0)ship_page_depart=true;
  if(ship_page==ShipPage::Flight&&event.item>=0&&unsigned(event.item)<ship_page_count){
   if(ship_page_tokens[event.item])select_custom_ship(ship_page_tokens[event.item]);else select_ship(ship_page_choices[event.item]);
   show_ship_page(page);
  }
 }
 bool run_ship_page(const NativeShipMenus& menu,ShipPage kind){
  if(ship_page_id<0)return false;
  FlagScope guard(native_menu_running);
  ship_page=kind;
  ship_page_ready=ship_page_back=ship_page_depart=false;
  show_ship_page(ship_page_id);
  const bool shown=menu.run_ship_page(kind==ShipPage::Boarding,[&](bool showing,int held,int pressed){
   constexpr int cross=0x40,triangle=0x10,start=0x800;
   if(!showing)return false;
   if(!ship_page_ready){
    if(!(held&(cross|triangle|start)))ship_page_ready=true;
    return false;
   }
   if((pressed&triangle)||(kind==ShipPage::Flight&&(pressed&start)))ship_page_back=true;
   if(kind==ShipPage::Boarding&&(pressed&cross))ship_page_depart=true;
   return ship_page_back||ship_page_depart;
  });
  ship_page=ShipPage::Closed;
  return shown;
 }
 void update_ship_pause(std::uint16_t pressed){
  ship_menu.available=selectable_ships();
  refresh_custom_menu();
  if(!ship_menu.available)return;
  if(!ship_menu.custom_cursor&&!(ship_menu.available&ship_bit(ship_menu.cursor)))ship_menu.open(identity,custom_ship_token);
  ship_menu.move(int((pressed&0x40)!=0)-int((pressed&0x10)!=0));
  const auto selected=ship_menu.cursor;
  if(pressed&0x4000){if(ship_menu.custom_cursor)select_custom_ship(ship_menu.custom_cursor);else select_ship(selected);}
 }
 bool selected_route_valid()const{
  return destination.supported()?entered_route.valid()&&voyage.resolved_route(entered)==entered_route: voyage.destination_unlocked(entered);
 }
 using FadeToBlack=void(*)(int);
 FadeToBlack native_departure_fade(){
  const auto fade=native_function<FadeToBlack>(*api,binding.fade_to_black,"void(i32)");
  if(!fade&&!fade_fallback_logged){api->log(mod,OPENRAC_LOG_WARN,"Native departure fade is unavailable; original ship travel retained");fade_fallback_logged=true;}
  return fade;
 }
 void skip_boarding_console(int current,int mode,int ship_state){
  if((!armed&&!awaiting_fleet)||current!=(armed?origin:awaiting_fleet_origin)||mode!=6||ship_state!=0||read<int>(address(binding.menu))==14||!timing_supported())return;
  const unsigned sequence=address(binding.boarding_sequence);
  const boarding::Playback playback{read<int>(sequence+0x34),read<int>(sequence+0x38),read<int>(sequence+0x3c),read<int16_t>(sequence+0x40),read<int16_t>(shared_ship()+disc::ship_variant_offset)};
  const auto* profile=armed?ship_profile(identity):boarding_profile();
  const auto entry=profile?profile->boarding_entry:boarding::EntryPresentation::PreserveEntry;
  const auto plan=boarding::plan(playback,true,boarding_exterior_sought,boarding_tail_finished,entry);
  if(plan.action==boarding::Action::SeekExterior){
   const auto parse=native_function<void(*)(int)>(*api,binding.parse_boarding_bank,"void(i32)");
   if(!parse)return;
   // Set the once flag before a native resource load, which may pump ticks.
   boarding_exterior_sought=true;parse(plan.bank);
   write<int>(sequence+0x34,plan.time_before_next_tick);
   write<int>(sequence+0x38,plan.frame_before_next_tick);
   write<int>(sequence+0x3c,plan.bank);
   log("Boarding console omitted; authored exterior shot resumes next tick");
  }else if(plan.action==boarding::Action::FinishBoarding){
   boarding_tail_finished=true;write<int>(sequence+0x34,plan.time_before_next_tick);
   log("Boarding dashboard omitted; native cleanup resumes next tick");
  }
 }
 int provisional_destination(const std::array<bool,19>& available)const{
  int fallback=-1;for(std::size_t i=0;i<voyage.catalog_count();++i){const auto& d=voyage.catalog_data()[i];
   if(celestial_body_for_level(d.level)==celestial_body_for_level(origin))continue;
   if(coordinates_for_body(available,d.level))return d.level;
   if(fallback<0)fallback=d.level;
  }return fallback;
 }
 space_voyages_state_v1 state()const{space_voyages_state_v1 s{};s.size=sizeof s;s.phase=unsigned(voyage.phase());s.origin=voyage.origin();s.destination=voyage.target_level();s.candidate=voyage.candidate()?voyage.candidate()->level:-1;s.candidate_unlocked=voyage.candidate_unlocked();s.paused=paused||map_requested||map_open;const auto f=voyage.flight();s.position[0]=f.position.x;s.position[1]=f.position.y;s.position[2]=f.position.z;s.speed=f.speed;return s;}
 void event(){const auto snapshot=state();const auto copy=listeners;for(const auto& l:copy)if(l.fn){bool live=false;for(const auto& current:listeners)if(current.token==l.token)live=true;if(live)try{l.fn(l.user,&snapshot);}catch(...){api->log(mod,OPENRAC_LOG_WARN,"A Space Voyages listener threw an exception");}}}
 void snapshot_visual(){
  previous_visual=voyage.presentation_flight();previous_entry=voyage.space_entry_progress();previous_approach=voyage.approach_progress();
  previous_visual_phase=voyage.phase();previous_scene_seconds=voyage.scene_seconds();previous_damage=voyage.ship_damage();
 }
 void audio_tick(float seconds){
  if(!audio_enabled)return;
  if(!audio_started){
   audio_started=true;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
   if(!audio.initialize(assets.audio,official_audio->backend()))throw std::runtime_error("Failed to start native space audio");
   log("Scene audio initialized in OpenRAC mixer: original Gemlik stream and native effects group");
#else
   if(!audio.initialize(assets.audio,audio_sdk.backend()))throw std::runtime_error("Failed to acquire transient audio resources");
   log("Scene audio initialized in OpenRAC mixer: original Gemlik music, engines and combat cues");
#endif
  }
  SceneAudioFrame frame;frame.seconds=seconds;frame.scene_seconds=voyage.scene_seconds();frame.ship_class=ship;frame.identity=identity;
  frame.boost_fraction=voyage.flight().boost_fraction;frame.paused=paused;frame.free_flight=voyage.phase()==Phase::FreeFlight;
  frame.listener_position=voyage.presentation_flight().camera.position;
  frame.damage=voyage.ship_damage();frame.combat=&voyage.combat();audio.tick(frame);
  if(audio.stats().failed)throw std::runtime_error("Transient audio backend failed during space travel");
 }
 void audio_log()const{
  if(!audio_started)return;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  const auto& s=audio.stats();
  char message[240];std::snprintf(message,sizeof message,"Native space audio: music=%llu engines=%llu lasers=%llu effects=%llu",
   static_cast<unsigned long long>(s.music_starts),static_cast<unsigned long long>(s.engine_starts),
   static_cast<unsigned long long>(s.laser_events),static_cast<unsigned long long>(s.one_shots_played));log(message);
#else
  const auto& s=audio.stats();openrac_transient_audio_stats mixed{};mixed.size=sizeof mixed;api->transient_audio_stats(mod,&mixed);
  char message[768];std::snprintf(message,sizeof message,"scene audio: active=%d paused=%d clips=%u voices=%u music=%llu engines=%llu turbo=%llu lasers=%llu impacts=%llu rocks=%llu hits=%llu deaths=%llu respawns=%llu dropped=%llu mixed-frames=%llu nonzero-frames=%llu pre-global-peak=%.6f played=%llu skipped-spatial=%llu",int(s.active),int(s.paused),mixed.clips,mixed.voices,static_cast<unsigned long long>(s.music_starts),static_cast<unsigned long long>(s.engine_starts),static_cast<unsigned long long>(s.turbo_starts),static_cast<unsigned long long>(s.laser_events),static_cast<unsigned long long>(s.impact_events),static_cast<unsigned long long>(s.rock_destructions),static_cast<unsigned long long>(s.ship_hits),static_cast<unsigned long long>(s.ship_destructions),static_cast<unsigned long long>(s.respawns),static_cast<unsigned long long>(s.dropped_one_shots),static_cast<unsigned long long>(mixed.rendered_frames),static_cast<unsigned long long>(mixed.nonzero_frames),mixed.peak,static_cast<unsigned long long>(s.one_shots_played),static_cast<unsigned long long>(s.skipped_spatial_cues));log(message);
#endif
 }
 void closing(){
  audio_log();audio.close();
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  official_audio->close();official_renderer->close();
#else
  renderer.close();
#endif
  log("Space presentation resources released before native world resumes");
 }
 void frame(){
  if(in_scene||native_menu_running)return;const int current=api->loaded_level();
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  official_travel->observe();
#endif
  if(custom_ship_token&&voyage.phase()!=Phase::FreeFlight)validate_custom_ship(true);
  if(armed&&current!=origin){
   armed=false;origin=entered=-1;arrival_presented=false;
   boarding_exterior_sought=boarding_tail_finished=false;destination.cancel();entered_route={};voyage.cancel();event();
   log("Departure interrupted by a level change; native control retained");
  }
  if(current<0||current>18)return;++frames;
  const auto shared=shared_ship();const int scene=read<int>(shared+0x20),mode=read<int>(address(binding.cinematic_mode));
  const bool handoff_menu=mode==3&&scene==0&&read<int>(address(binding.menu))==14;
  if(awaiting_fleet&&(current!=awaiting_fleet_origin||scene!=0||(mode!=6&&!handoff_menu))){awaiting_fleet=false;awaiting_fleet_origin=-1;}
  if(native_only_departure&&(current!=native_only_origin||mode!=6)){native_only_departure=false;native_only_origin=-1;}
  if(voyage.phase()==Phase::Arrival&&current==entered&&mode==0){voyage.arrival_complete();event();log("Native landing completed; campaign control restored");}
  // State0 is the existing boarding cinematic; state8 is an arrival and must
  // never arm another departure. Leave first-flight story routes untouched.
  if(!armed&&!native_only_departure&&origin_supported(current)&&scene==0&&(mode==6||(awaiting_fleet&&handoff_menu))&&ordinary_departure_allowed(current,native_coordinates(),native_visits())){
   if(!timing_supported()||!native_departure_fade())return;
   garage.bind_loaded();DestinationRoute from;bool waiting_provider=false;
   if(!refresh_routes(&from,&waiting_provider)||from.native_level!=current){
    if(waiting_provider&&mode==6){
     if(!awaiting_fleet){awaiting_fleet=true;awaiting_fleet_origin=current;boarding_exterior_sought=boarding_tail_finished=false;log("Boarding awaits verified garage identity before the native handoff");}
     skip_boarding_console(current,mode,scene);return;
    }
    retain_native_departure(current,"Logical origin is unavailable; original travel retained");return;
   }
   const auto available=coordinates();
   const auto* profile=boarding_profile();
   if(!profile){
    retain_native_departure(current,"This ship has no compatible free-flight appearance; original travel retained");return;
   }
   if(voyage.begin(from,available,profile->identity)){
    armed=true;origin=current;ship=profile->native_carrier_class;identity=profile->identity;
    if(!awaiting_fleet)boarding_exterior_sought=boarding_tail_finished=false;
    awaiting_fleet=false;awaiting_fleet_origin=-1;
    if(trace){char appearance[192]{};std::snprintf(appearance,sizeof appearance,"Boarding identity captured: stable-id=%u carrier=%d appearance=%s",unsigned(identity),ship,profile->asset_id);log(appearance);}
    log("Boarding detected; preparing free flight after the original ship entry");event();
   }
  }
  skip_boarding_console(current,mode,scene);
  if(armed&&read<int>(address(binding.menu))==14){
   DestinationRoute confirmed_origin;const bool verified_origin=refresh_routes(&confirmed_origin);
   const auto* confirmed_profile=boarding_profile();
   if(!verified_origin||confirmed_origin!=voyage.origin_route()||!confirmed_profile||confirmed_profile->identity!=identity||confirmed_profile->native_carrier_class!=ship){
    retain_native_departure(current,"Boarding identity or logical origin changed before the native handoff; original travel retained");return;
   }
   if(ship_page_id>=0){
    const NativeShipMenus menu(*api);
    log("Waiting for explicit boarding confirmation");
    const bool shown=run_ship_page(menu,ShipPage::Boarding);
    if(!shown){
     retain_native_departure(current,"Native boarding prompt unavailable; original destination selection retained");return;
    }
    if(!ship_page_depart||ship_page_back){
     const auto land=prepare_target();
     retain_native_departure(current,"Boarding canceled; returning to the original landing pad");
     if(land){write<int>(address(binding.menu),0);land(current);}
     return;
    }
    log("Boarding confirmed with Cross");
   }
   const auto available=coordinates();const int staging=provisional_destination(available);
   if(staging>=0){
    // Same native departure initializer as the map's confirmation. Its target
    // is provisional until the transition hook, before any destination loads.
    const auto prepare=prepare_target();
    if(prepare){
     if(destination.supported()&&!destination.begin_departure(voyage.origin_route())){
      if(trace){char context[192]{};std::snprintf(context,sizeof context,"Destination departure native context: mode=%d ship-state=%d menu=%d",read<int>(address(binding.cinematic_mode)),read<int>(shared_ship()+0x20),read<int>(address(binding.menu)));log(context);}
      retain_native_departure(current,"Destination handoff could not retain the origin; native ship menu retained");return;
     }
     write<int>(address(binding.menu)+0xc,1);write<int>(address(binding.menu),0);FlagScope preparing(preparing_departure);prepare(staging);log("Native map bypassed; original departure running");
    }
   }
  }
  if(trace&&frames%120==0){char message[180];std::snprintf(message,sizeof message,"world level=%d mode=%d ship-state=%d menu=%d armed=%d",current,mode,scene,read<int>(address(binding.menu)),int(armed));log(message);}
 }
 using PrepareTarget=void(*)(int);
 PrepareTarget prepare_target()const noexcept{
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  // The host's named entry can resolve its outer destination wrapper. On our
  // own confirmation, use the same path as our registered hook explicitly.
  return original_travel?&start_native_travel:nullptr;
#else
  return native_function<PrepareTarget>(*api,binding.prepare_target,"void(i32)");
#endif
 }
 int tick(float seconds,unsigned short held,const unsigned char analog[4]){
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  const auto presented=official_renderer->presented_serial();
  if(arrival_serial&&presented>=arrival_serial)arrival_presented=true;
  if(destruction_serial&&presented>=destruction_serial){
   voyage.acknowledge_destruction_frame();destruction_serial=0;
  }
  if(menu_serial&&presented>=menu_serial)map_backdrop_presented=true;
#endif
  if(custom_ship_token)validate_custom_ship();
  if(map_requested||ship_page_requested)return map_backdrop_presented||!error.empty()?0:1;
  if(trace){const auto now=std::chrono::steady_clock::now();if(previous_tick.time_since_epoch().count()){const double ms=std::chrono::duration<double,std::milli>(now-previous_tick).count();frame_ms+=ms;frame_max_ms=std::max(frame_max_ms,ms);++timed_frames;}previous_tick=now;}
  if(!error.empty()){entered=-1;return 0;}
  if(trace&&diagnostic_scene.cancel_tick()){
   entered=-1;entered_route={};arrival_presented=false;
   char message[180]{};std::snprintf(message,sizeof message,"QA scene lease cancellation: trip=%u tick=%u; no destination selected",diagnostic_scene.scene_count(),diagnostic_scene.tick_count());log(message);
   return 0;
  }
  if(entered>=0){
   if(!refresh_routes()){error="Logical destination context was lost";return 0;}
   voyage.set_coordinates(coordinates());
   // Several catch-up ticks can precede one draw. Releasing on the next tick
   // alone could discard the final fade before it was ever presented.
   if(selected_route_valid())return arrival_presented?0:1;
   destination.discard_prepared();entered=-1;entered_route={};arrival_presented=false;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
   arrival_serial=0;
#endif
   voyage.cancel_arrival_to_flight();event();log("Destination revoked after final presentation; free flight resumed");
  }
  ++scene_ticks;
  resume_buttons &= held;
  held &= static_cast<std::uint16_t>(~resume_buttons);
  const auto pressed=static_cast<std::uint16_t>(held&~last_scene_buttons);
  last_scene_buttons=held;
  const bool was_paused=paused;
  if(scene_ticks>1&&((pressed&8)||(paused&&(pressed&0x1000)))){
   paused=!paused;
   if(paused){
    ship_menu.open(identity,custom_ship_token);
    if(ship_page_id>=0&&map_available&&voyage.phase()==Phase::FreeFlight&&!voyage.ship_damage().destroyed){
     ship_page_requested=true;map_backdrop_presented=false;snapshot_visual();return 1;
    }
   }
   else{
    // A button used in pause must be released before it can boost, fire,
    // steer, open the map or enter a destination.
    resume_buttons|=held;
    held=0;
   }
  }
  const bool select=(held&1)!=0;
  const bool open_map=select&&!last_select&&map_available&&!paused&&voyage.phase()==Phase::FreeFlight&&!voyage.ship_damage().destroyed;
  last_select=select;
  if(open_map){map_requested=true;map_backdrop_presented=false;snapshot_visual();return 1;}
  const auto vertical=direct_vertical?VerticalInput::Direct:VerticalInput::NativeAircraft;
  FlightInput input=flight_input_from_pad(analog,held,vertical,read<unsigned char>(address(binding.mirror))!=0);
  // QA supplies already-normalized flight commands after player-pad decoding.
  // Its controller-space input must not pass through the raw stick curve.
  bool triangle=(held&0x1000)!=0;diagnostics.apply(voyage,input,triangle);
  snapshot_visual();
  if(!refresh_routes()){error="Logical origin context changed during free flight";return 0;}
  if(paused)update_ship_pause(was_paused?pressed:0);
  const auto previous=voyage.phase();voyage.set_coordinates(coordinates());voyage.tick(seconds,input,triangle,paused,weapon_fire_from_pad(held));if(previous!=voyage.phase())event();
  if(trace&&previous==Phase::FreeFlight&&voyage.phase()==Phase::Approach){
#ifdef SPACE_VOYAGES_STOCK_CLIENT
   const auto& shown=official_renderer->last_stats();
#else
   const auto& shown=renderer.last_stats();
#endif
   char message[200];std::snprintf(message,sizeof message,"entry prompt handoff: destination=%d last-drawn-candidate=%d glyphs=%u font=%u",voyage.target_level(),shown.prompt_candidate,shown.prompt_glyphs,shown.font_texture);log(message);
  }
  audio_tick(seconds);if(trace&&scene_ticks%120==0)audio_log();
  const auto& hull=voyage.ship_damage();
  if(hull.respawns!=previous_damage.respawns){snapshot_visual();log("Ship restored at safe departure pose; cinematic space entry resumes without loading a planet");}
  if(trace&&hull.damage_events!=previous_damage.damage_events){char message[180];std::snprintf(message,sizeof message,"ship impact: normal-speed=%.3f hull=%d/%d events=%u",hull.last_impact_speed,hull.hull,hull.max_hull,hull.damage_events);log(message);}
  // Arrival listeners may revoke coordinates. Validate their final state before
  // yielding the scene, so no provisional native destination can leak through.
  if(voyage.phase()==Phase::Arrival){
   voyage.set_coordinates(coordinates());
   if(voyage.resolved_route(voyage.target_level())!=voyage.target_route()){voyage.cancel_arrival_to_flight();event();log("Destination revoked at handoff; free flight resumed");}
  }
  if(destination.supported()){
   if(voyage.phase()==Phase::Approach||voyage.phase()==Phase::Arrival){
    if(destination.prepared_route()!=voyage.target_route()){
     destination.discard_prepared();
     if(!destination.prepare(voyage.target_route())){error="Destination could not be prepared; returning to the logical origin";return 0;}
    }
   }else if(destination.prepared_route().valid())destination.discard_prepared();
  }
  if(trace&&scene_ticks%120==0){const auto& f=voyage.flight();char message[384];std::snprintf(message,sizeof message,"flight tick=%u phase=%u position=(%.2f,%.2f,%.2f) speed=%.2f candidate=%d unlocked=%d input=(%.3f,%.3f) yaw=%.3f pitch=%.3f model-roll=%.3f camera-roll=%.3f",scene_ticks,unsigned(voyage.phase()),f.position.x,f.position.y,f.position.z,f.speed,voyage.candidate()?voyage.candidate()->level:-1,int(voyage.candidate_unlocked()),input.horizontal,input.vertical,f.yaw,f.pitch,f.model_roll,f.camera.roll);log(message);}
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  if(trace&&scene_ticks%120==0){
   const auto& stats=official_renderer->last_stats();
   char message[220];std::snprintf(message,sizeof message,"Native scene: props=%u asteroids=%u thrusters=%u projectiles=%u tick-mean-ms=%.3f",
    stats.props,stats.asteroids,stats.thrusters,stats.projectiles,timed_frames?frame_ms/timed_frames:0.);log(message);
   frame_ms=frame_max_ms=draw_ms=draw_max_ms=0;timed_frames=timed_draws=0;
  }
#else
  if(trace&&scene_ticks%120==0){const auto& stats=renderer.last_stats();char message[280];std::snprintf(message,sizeof message,"scene timing: frames=%u mean-ms=%.3f max-ms=%.3f cpu-draw-ms=%.3f cpu-draw-max-ms=%.3f draws=%u artificial-draws=%u triangles=%u",timed_frames,timed_frames?frame_ms/timed_frames:0.,frame_max_ms,timed_draws?draw_ms/timed_draws:0.,draw_max_ms,stats.draws,stats.artificial_draws,stats.triangles);log(message);frame_ms=frame_max_ms=draw_ms=draw_max_ms=0;timed_frames=timed_draws=0;}
  if(trace&&scene_ticks%120==0&&voyage.asteroid_layout()){const auto& stats=renderer.last_stats();const auto& contact=voyage.asteroid_contacts();char message[260];std::snprintf(message,sizeof message,"asteroids: count=%zu contacts=%llu camera-obstructed=%d camera-lateral=%d boom=%.4f draws=%u instances=%u culled-batches=%u",voyage.asteroid_layout()->asteroids().size(),static_cast<unsigned long long>(contact.total_contacts),int(contact.camera_occluded),int(contact.camera_lateral),contact.camera_fraction,stats.asteroid_draws,stats.asteroid_instances,stats.asteroid_culled_batches);log(message);}
  if(trace&&scene_ticks%120==0){const auto& stats=renderer.last_stats();char message[280];std::snprintf(message,sizeof message,"ship state: hull=%d hud=%.3f damaged=%u destroyed=%d progress=%.4f respawns=%u intro=%d thrusters=%u effect-draws=%u effect-sprites=%u boost=%.4f",hull.hull,hull.hud_hull,hull.damage_events,int(hull.destroyed),hull.destruction_progress,hull.respawns,int(hull.respawn_intro),stats.thrusters,stats.exhaust_draws,stats.effect_sprites,voyage.flight().boost_fraction);log(message);}
  if(trace&&scene_ticks%120==0){const auto& combat=voyage.combat();const auto& stats=renderer.last_stats();char message[280];std::snprintf(message,sizeof message,"space combat: ship=%d armed=%d fire-held=%d shots=%llu destroyed=%llu mask-revision=%llu projectile-revision=%llu laser-draws=%u laser-instances=%u impact-sprites=%u",ship,int(combat.state().armed),int(weapon_fire_from_pad(held)),static_cast<unsigned long long>(combat.state().shots),static_cast<unsigned long long>(combat.state().destroyed),static_cast<unsigned long long>(combat.revision()),static_cast<unsigned long long>(combat.projectile_revision()),stats.projectile_draws,stats.projectiles,stats.impact_sprites);log(message);}
#endif
  // Present the completed approach once before release. The host retains this
  // final image while the native loader resumes, instead of the old planet.
  const auto selected_route=voyage.target_route();const int selected=voyage.take_destination();if(selected>=0){entered=selected;entered_route=selected_route;arrival_presented=false;log("Approach complete; presenting the final frame before the original loader");}return 1;
 }
 void draw(int w,int h,float alpha){
  const auto started=std::chrono::steady_clock::now();
  try{
#ifndef SPACE_VOYAGES_STOCK_CLIENT
   renderer.set_control_labels(sdk.control_labels());
   // Explicit diagnostic fixture: reproduce a blend equation left by the
   // native PS2 effects renderer. Player launchers clear every QA variable.
   if(diagnostic_subtractive_blend){
    const auto equation=reinterpret_cast<void(*)(unsigned)>(api->transient_gl_proc("glBlendEquation"));
    if(!equation)throw std::runtime_error("Inherited-state diagnostic requires glBlendEquation");
    equation(0x800b); // GL_FUNC_REVERSE_SUBTRACT
   }
#endif
   // A completed approach must really present its final black frame before
   // releasing the native loader, even if the display is between physics ticks.
   const float t=paused||voyage.phase()==Phase::Arrival||voyage.phase()!=previous_visual_phase?1.f:
       (std::isfinite(alpha)?std::clamp(alpha,0.f,1.f):1.f);
   const auto visual=presentation::interpolate(previous_visual,voyage.presentation_flight(),t);
   const float entry=previous_entry+(voyage.space_entry_progress()-previous_entry)*t;
   const float approach=previous_approach+(voyage.approach_progress()-previous_approach)*t;
   const float scene_seconds=float(previous_scene_seconds+(voyage.scene_seconds()-previous_scene_seconds)*t);
   auto damage=voyage.ship_damage();
   damage.hit_flash=previous_damage.hit_flash+(damage.hit_flash-previous_damage.hit_flash)*t;
   damage.hud_hull=previous_damage.hud_hull+(damage.hud_hull-previous_damage.hud_hull)*t;
   if(damage.destroyed&&previous_damage.destroyed)damage.destruction_progress=previous_damage.destruction_progress+(damage.destruction_progress-previous_damage.destruction_progress)*t;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
   official_renderer->set_control_labels(sdk.control_labels());
   if(!official_renderer->initialized())official_renderer->begin(voyage,engine_flames);
   official_renderer->update(voyage,visual,identity,paused&&!ship_page_requested,entry,approach,
      scene_seconds,&damage,waypoint,map_available,map_requested||ship_page_requested,&ship_menu,custom_ship_token);
   const auto serial=official_renderer->presentation_serial();
   if((map_requested||ship_page_requested)&&!menu_serial)menu_serial=serial;
   if(damage.destroyed&&damage.respawn_ready&&damage.destruction_progress>=1.f&&!destruction_serial)destruction_serial=serial;
   if(voyage.phase()==Phase::Arrival&&entered>=0&&!arrival_serial)arrival_serial=serial;
   const auto& shown=official_renderer->last_stats();
#else
   renderer.set_ship_registry(&ship_registry);
   renderer.initialize(api->transient_gl_proc,voyage.asteroid_layout(),engine_flames);
   renderer.draw(voyage,visual,w,h,identity,paused&&!ship_page_requested,entry,approach,scene_seconds,&damage,waypoint,map_available,map_requested||ship_page_requested,&ship_menu,custom_ship_token);
   if(map_requested||ship_page_requested)map_backdrop_presented=true;
   const auto& shown=renderer.last_stats();
#endif
   if(trace){if(shown.prompt_candidate!=last_prompt_candidate||voyage.phase()!=last_prompt_phase){
    char message[260];std::snprintf(message,sizeof message,"HUD prompt draw: phase=%u simulation-candidate=%d submitted-candidate=%d glyphs=%u font=%u alpha=%.3f rect=(%.2f,%.2f,%.2f,16) viewport=(%d,%d)",unsigned(voyage.phase()),voyage.candidate()?voyage.candidate()->level:-1,shown.prompt_candidate,shown.prompt_glyphs,shown.font_texture,shown.prompt_alpha,shown.prompt_x,shown.prompt_y,shown.prompt_width,w,h);log(message);
    last_prompt_candidate=shown.prompt_candidate;last_prompt_phase=voyage.phase();
   }}
#ifndef SPACE_VOYAGES_STOCK_CLIENT
   // A catch-up burst must not skip the final black picture and interpolate
   // the old wreck across the galaxy. Only a successful draw may acknowledge.
   if(damage.destroyed&&damage.respawn_ready&&damage.destruction_progress>=1.f)voyage.acknowledge_destruction_frame();
   if(voyage.phase()==Phase::Arrival&&entered>=0)arrival_presented=true;
#endif
  }catch(const std::exception& e){error=e.what();}
  if(trace){const double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-started).count();draw_ms+=ms;draw_max_ms=std::max(draw_max_ms,ms);++timed_draws;}
 }
 void finish_native_travel(bool committed){
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  if(committed)return;
  if(!official_travel->cancel()){
   log("Native same-origin landing could not be started");
   return;
  }
  FlagScope suspend_frame(in_scene);
  // PAL's own state8 landing restores the hero, ship and world together.
  for(unsigned frame=0;frame<1800&&!official_travel->returning_finished()&&
      official_travel->state()!=OfficialTravel::State::Failed;++frame){
   official_travel->pump_begin();official_travel->update_takeoff();
   official_travel->draw_origin();official_travel->pump_end();
  }
#else
  (void)committed;
  FlagScope preserve(preserving_ship);original();
#endif
 }
 void fallback_transition(const char* reason){
  destination.cancel();armed=false;entered=-1;entered_route={};arrival_presented=false;
  // A provisional destination was only used to prepare take-off. An adapter
  // failure must not turn that staging value into an unintended journey.
  if(api->loaded_level()==origin)write<int>(address(binding.pending_destination),origin);
  voyage.cancel();event();log(reason);
  finish_native_travel(false);
 }
 void transition(){
  if(!armed||origin!=api->loaded_level()){finish_native_travel(false);return;}
  if(destination.supported()&&!destination.has_departure()){
   retain_native_departure(origin,"Departure did not pass through the owned destination handoff; original travel retained");
   finish_native_travel(false);return;
  }
  const auto fade=native_departure_fade();
  if(!timing_supported()||!fade){fallback_transition("Departure presentation unavailable; native return to origin retained");return;}
  if(sdk.save_data_supported()&&!garage.bound()){
   const auto preferred=preference.departure(voyage.boarded_ship(),owned_ships());
   if(voyage.restore_departure_ship(preferred)){
    identity=preferred;ship=ship_profile(preferred)->native_carrier_class;save_preference();
   }
  }
  if(!voyage.begin_space_entry()){fallback_transition("Departure state changed; native return to origin retained");return;}
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  official_renderer->set_language(language());
  arrival_serial=destruction_serial=menu_serial=0;
#else
  renderer.set_language(language());
#endif
  const NativeShipMenus map(*api);
  map_available=map.available();map_requested=ship_page_requested=last_select=false;resume_buttons=0;waypoint=-1;
  in_scene=true;paused=false;last_scene_buttons=0;scene_ticks=0;entered=-1;entered_route={};arrival_presented=false;error.clear();audio_started=false;last_prompt_candidate=-2;last_prompt_phase=Phase::Ground;
  // The hook runs before the original transition's own fade. Finish the last
  // exterior picture through that same native helper, then acquire the scene
  // already at black. It pumps on_frame callbacks, so in_scene is set first.
  fade(12);
  log("Native departure faded to black before the free-flight scene");
  snapshot_visual();
  previous_tick={};frame_ms=frame_max_ms=draw_ms=draw_max_ms=0;timed_frames=timed_draws=0;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  OfficialLoopSource callbacks{};
#else
  openrac_transient_source callbacks{};callbacks.size=sizeof callbacks;
#endif
  callbacks.user=this;
  callbacks.tick=+[](void* ptr,float seconds,uint16_t held,const uint8_t analog[4])->int{auto& s=*static_cast<Session*>(ptr);try{return s.tick(seconds,held,analog);}catch(const std::exception& e){s.error=e.what();return 0;}};
  callbacks.draw=+[](void* ptr,int w,int h){static_cast<Session*>(ptr)->draw(w,h,1.f);};
#ifndef SPACE_VOYAGES_STOCK_CLIENT
  callbacks.closing=+[](void* ptr){static_cast<Session*>(ptr)->closing();};
  callbacks.draw_interpolated=+[](void* ptr,int w,int h,float alpha){static_cast<Session*>(ptr)->draw(w,h,alpha);};
#endif
  if(trace)diagnostic_scene.begin_scene();
  log("Entering isolated free-flight scene; campaign world suspended");
  int result;
  for(;;){
#ifdef SPACE_VOYAGES_STOCK_CLIENT
   result=official_travel->run_free_flight(callbacks);
#else
   result=api->transient_run(mod,&callbacks);
#endif
   if(result!=OPENRAC_HOOK_OK||!error.empty()||(!map_requested&&!ship_page_requested))break;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
   menu_serial=0;
   if(audio_started)official_audio->backend().pause(official_audio.get(),true);
#endif
   if(ship_page_requested){
    ship_page_requested=false;
    if(run_ship_page(map,ShipPage::Flight)){
     paused=false;
     log("Native ship selection page closed; free flight resumed");
    }
#ifdef SPACE_VOYAGES_STOCK_CLIENT
    if(audio_started)official_audio->backend().pause(official_audio.get(),false);
#else
    audio_started=false;
#endif
    resume_buttons=0xffff;last_scene_buttons=0;previous_tick={};
    continue;
   }
   map_requested=false;
   log("Opening native ship galaxy map for waypoint selection");
   const auto* tracked=active_waypoint(voyage,waypoint);
   int selected;
   {
    FlagScope showing_map(map_open);
    selected=map.run_galaxy_map(tracked?tracked->level:origin);
   }
   voyage.set_coordinates(coordinates());
   if(active_waypoint(voyage,selected))waypoint=selected==waypoint?-1:selected;
   if(trace){char message[96];std::snprintf(message,sizeof message,"Native ship map closed: selected=%d waypoint=%d",selected,waypoint);log(message);}
   // The owner has released its transient textures and voices, but the voyage
   // state is intact. A held confirmation cannot boost, fire or land on return.
#ifdef SPACE_VOYAGES_STOCK_CLIENT
   if(audio_started)official_audio->backend().pause(official_audio.get(),false);
#else
   audio_started=false;
#endif
   resume_buttons=0xd409;last_scene_buttons=0;previous_tick={};
   last_prompt_candidate=-2;last_prompt_phase=Phase::Ground;
  }
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  closing();
#endif
  in_scene=false;armed=false;
  if(!error.empty())api->log(mod,OPENRAC_LOG_ERROR,error.c_str());
  const bool logical_origin_valid=refresh_routes();
  voyage.set_coordinates(coordinates());
  const bool chosen=result==OPENRAC_HOOK_OK&&error.empty()&&arrival_presented&&logical_origin_valid&&entered>=0&&selected_route_valid();
  const bool committed=chosen&&(!destination.supported()||
      (destination.prepared_route()==entered_route&&destination.commit()))
#ifdef SPACE_VOYAGES_STOCK_CLIENT
      &&official_travel->commit(entered,ship)
#endif
      ;
  if(committed){write<int>(address(binding.pending_destination),entered);diagnostics.completed();}
  else {
   destination.cancel();
   if(api->loaded_level()==origin)write<int>(address(binding.pending_destination),origin);
   voyage.cancel();entered_route={};event();log("Space flight cancelled; returning to the departure world");
  }
  finish_native_travel(committed);
  destination.cancel();
 }
};
std::unique_ptr<Session> session;
#ifdef SPACE_VOYAGES_STOCK_CLIENT
void start_native_travel(int target){
 if(!session||!session->armed||!session->preparing_departure||
    session->origin!=session->api->loaded_level()||target==session->origin){
  original_travel(target);
  return;
 }
 auto& s=*session;
 if(!s.official_travel->prepare(original_travel,target,s.ship)){
  s.retain_native_departure(s.origin,"Public ship hook could not acquire takeoff; landing at the origin");
  original_travel(s.origin);
  return;
 }
 {
  FlagScope owned(s.in_scene);
  for(unsigned frame=0;frame<1800&&!s.official_travel->takeoff_finished()&&
      s.official_travel->state()!=OfficialTravel::State::Failed;++frame){
   s.official_travel->pump_begin();s.official_travel->update_takeoff();
   s.official_travel->draw_origin();s.official_travel->pump_end();
  }
 }
 if(!s.official_travel->hold_world()){
  s.retain_native_departure(s.origin,"Native takeoff did not complete; returning to the origin");
  if(s.api->loaded_level()==s.origin)original_travel(s.origin);
  return;
 }
 s.transition();
}
void init_native_transition(int mode){
 if(session)session->official_travel->on_init_transition(mode,original_init_transition);
 else original_init_transition(mode);
}
#else
void transition(){if(session)session->transition();else original();}
void initialize_runtime(){
 // Native travel normally infers a ship from destination/progression flags.
 // The free-flight journey retains the physical ship that was boarded. Set
 // the variant before archives/textures/gameplay are selected, not afterwards.
 if(session&&session->preserving_ship){session->write<int16_t>(session->shared_ship()+disc::ship_variant_offset,int16_t(session->ship-531));session->log("Departure ship retained for native flight and landing");}
 original_initialize();
}
#endif
int save_data(int slot,int flags){
 // The native departure helper saves with its provisional target. Preserve its
 // ordinary checkpoint/slot machinery, but serialize the current planet until
 // the player actually chooses a destination in free flight.
 if(session&&session->preparing_departure&&flags>=0){flags=-1;session->log("Native departure checkpoint kept on the origin planet");}
 return original_save(slot,flags);
}
int get_state(space_voyages_state_v1* out){if(!session||!out||out->size<sizeof(*out))return 0;*out=session->state();return 1;}
int subscribe(space_voyages_listener_v1 fn,void* user,unsigned* token){if(!session||!fn||!token)return 0;for(auto& l:session->listeners)if(!l.fn){unsigned id=session->next_token++;if(!id)id=session->next_token++;l={fn,user,id};*token=id;return 1;}return 0;}
int unsubscribe(unsigned token){if(!session||!token)return 0;for(auto& l:session->listeners)if(l.token==token){l={};return 1;}return 0;}
const space_voyages_api_v1 service{sizeof(service),1,get_state,subscribe,unsubscribe};
int register_ship(const space_voyages_ship_definition_v1* definition,std::uint32_t* token){
 if(!session)return SPACE_VOYAGES_SHIP_UNAVAILABLE;
 try{return session->ship_registry.add(definition,token,session->ship_registry_busy());}catch(...){return SPACE_VOYAGES_SHIP_CAPACITY;}
}
int unregister_ship(std::uint32_t token){
 if(!session)return SPACE_VOYAGES_SHIP_UNAVAILABLE;
 return session->ship_registry.remove(token,session->ship_registry_busy());
}
int select_custom_ship(std::uint32_t token){
 if(!session)return SPACE_VOYAGES_SHIP_UNAVAILABLE;
 try{return session->select_custom_ship(token);}catch(...){return SPACE_VOYAGES_SHIP_UNAVAILABLE;}
}
int get_ship_selection(space_voyages_ship_selection_v1* out){
 if(!session||!out||out->size<sizeof(*out))return SPACE_VOYAGES_SHIP_INVALID;
 *out={sizeof(*out),unsigned(session->identity),session->custom_ship_token};return SPACE_VOYAGES_SHIP_OK;
}
const space_voyages_ships_api_v1 ship_service{sizeof(ship_service),SPACE_VOYAGES_SHIPS_API_VERSION,register_ship,unregister_ship,select_custom_ship,get_ship_selection};
}
extern "C" {OPENRAC_MOD_DEFINE("space-voyages",SPACE_VOYAGES_VERSION)}
extern "C" OPENRAC_MOD_EXPORT const space_voyages_api_v1* openrac_space_voyages_query(unsigned version){return session&&version==1?&service:nullptr;}
extern "C" OPENRAC_MOD_EXPORT const space_voyages_ships_api_v1* openrac_space_voyages_ships_query(unsigned version){return session&&version==SPACE_VOYAGES_SHIPS_API_VERSION?&ship_service:nullptr;}
extern "C" OPENRAC_MOD_EXPORT int openrac_mod_load(const openrac_api* public_api,openrac_mod* mod){
#if OPENRAC_MOD_API_MINOR >= 20
 static std::unique_ptr<ClientApi> client;
#endif
 const ClientApi* api=nullptr;
 try{
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  if(!public_core_compatible(public_api)||public_api->api_minor<42||
     public_api->size<offsetof(openrac_api,service_find)+sizeof public_api->service_find)
   throw std::runtime_error("Space Voyages requires public OpenRAC interface 1.42 or newer");
  client=std::make_unique<ClientApi>(*public_api);api=client.get();
#elif OPENRAC_MOD_API_MINOR >= 20
  if(!public_core_compatible(public_api))
   throw std::runtime_error("Space Voyages requires official OpenRAC SDK interface 1.20 or newer");
#ifdef _WIN32
  const auto query=reinterpret_cast<space_voyages_bridge_query_fn>(GetProcAddress(GetModuleHandleW(nullptr),"openrac_space_voyages_bridge_query_v1"));
#else
  const auto query=reinterpret_cast<space_voyages_bridge_query_fn>(dlsym(RTLD_DEFAULT,"openrac_space_voyages_bridge_query_v1"));
#endif
  const auto* bridge=query?query(SPACE_VOYAGES_BRIDGE_ABI):nullptr;
  if(!bridge)throw std::runtime_error("Space Voyages scene transport unavailable; install the matching local client");
  client=std::make_unique<ClientApi>(*public_api,*bridge);api=client.get();
#else
  api=public_api;
#endif
#ifndef SPACE_VOYAGES_STOCK_CLIENT
  if(!has_scene_transport(api))throw std::runtime_error("Space Voyages requires a compatible private scene/audio transport");
#endif
  if(!api->memory||!api->relocate_data||!api->relocate_level_data||!api->function)throw std::runtime_error("Native memory relocation services unavailable");
  const auto* binding=disc::select(api->game,api->version);if(!binding)throw std::runtime_error("Space Voyages supports the canonical R&C1 PAL and NTSC-U programs");
#ifdef SPACE_VOYAGES_STOCK_CLIENT
  if(binding!=&disc::pal)throw std::runtime_error("This native Space Voyages build supports R&C1 PAL v2.00");
  if(!api->on_pad||!api->on_overlay_phases||!api->hook_entry||!api->game_data_dir)
   throw std::runtime_error("This OpenRAC game client lacks native input, graphics or game data support");
  OfficialAssets resources;
  auto data=locally_prepared_assets(api,mod,*binding,resources);
  session=std::make_unique<Session>(api,mod,*binding,std::move(data));
  session->configure_official(std::move(resources));
  if(api->hook(mod,"rac1.ship.travel_to","void(i32)",reinterpret_cast<void*>(&start_native_travel),reinterpret_cast<void**>(&original_travel))!=OPENRAC_HOOK_OK||
     api->hook(mod,"rac1.ship.init_transition","void(i32)",reinterpret_cast<void*>(&init_native_transition),reinterpret_cast<void**>(&original_init_transition))!=OPENRAC_HOOK_OK)
   throw std::runtime_error("Public PAL ship hooks are unavailable");
  if(api->on_pad(mod,+[](void*,int port,std::uint8_t* report,int size){
      if(session&&size>0)session->official_travel->capture_pad(port,report,static_cast<std::uint32_t>(size));
     },nullptr)!=OPENRAC_HOOK_OK||
     api->on_overlay_phases(mod,+[](void*,const openrac_overlay* overlay){
      if(session)session->official_renderer->overlay(overlay);
     },nullptr,OPENRAC_OVERLAY_PLAYING|OPENRAC_OVERLAY_SCENE|OPENRAC_OVERLAY_MENU)!=OPENRAC_HOOK_OK)
   throw std::runtime_error("Public input or native overlay registration failed");
#else
  auto data=locally_prepared_assets(api,mod,*binding);session=std::make_unique<Session>(api,mod,*binding,std::move(data));
  if(api->hook(mod,"rac1.space.transition","void()",reinterpret_cast<void*>(&transition),reinterpret_cast<void**>(&original))!=OPENRAC_HOOK_OK)throw std::runtime_error("Native space transition hook unavailable");
  if(api->hook(mod,"rac1.level.initialize_runtime","void()",reinterpret_cast<void*>(&initialize_runtime),reinterpret_cast<void**>(&original_initialize))!=OPENRAC_HOOK_OK)throw std::runtime_error("Native ship resource selection hook unavailable");
#endif
  session->load_preference();
  if(session->sdk.save_data_supported()&&!session->sdk.watch_save(+[](void*){if(session)session->load_preference();},nullptr))
   throw std::runtime_error("Official per-save change registration failed");
  if(api->hook(mod,"rac1.save.request_autosave","i32(i32,i32)",reinterpret_cast<void*>(&save_data),reinterpret_cast<void**>(&original_save))!=OPENRAC_HOOK_OK)throw std::runtime_error("Native departure checkpoint hook unavailable");
  if(!std::strcmp(binding->version,"pal")&&api->ui_page&&api->ui_pause_item&&api->ui_set&&api->ui_open){
   const int page=api->ui_page(mod,OPENRAC_UI_OWN_BACK,+[](void* user,int index,const openrac_ui_event* event){
    static_cast<Session*>(user)->ship_page_event(index,*event);
   },session.get());
   if(page>=0&&api->ui_pause_item(mod,"Space Voyages",page)==OPENRAC_HOOK_OK)session->ship_page_id=page;
  }
  if(api->on_frame(mod,+[](void*){if(session)session->frame();},nullptr))throw std::runtime_error("Frame registration failed");
  if(session->sdk.mod_services_supported()){
   if(session->sdk.provide_service("space-voyages/travel",1,&service,sizeof service)!=OPENRAC_HOOK_OK||
      session->sdk.provide_service(SPACE_VOYAGES_SHIPS_SERVICE_NAME,SPACE_VOYAGES_SHIPS_API_VERSION,&ship_service,sizeof ship_service)!=OPENRAC_HOOK_OK)
    throw std::runtime_error("Official Space Voyages service registration failed");
  }
  {char message[128];std::snprintf(message,sizeof message,"Native disc binding selected: %s",binding->name);session->log(message);}
  session->log(session->assets.full_galaxy?"Space Voyages: 18 destinations, native Gemlik flight, scene-local combat and original game audio":"Space Voyages prototype: Novalis/Kerwan/Eudora, native Gemlik flight");return 0;
 }catch(const std::exception& e){if(public_api&&public_api->size>=offsetof(openrac_api,fail)+sizeof public_api->fail&&public_api->api_major==1&&public_api->fail)public_api->fail(mod,e.what());session.reset();return 1;}
}
extern "C" OPENRAC_MOD_EXPORT void openrac_mod_unload(){session.reset();}
