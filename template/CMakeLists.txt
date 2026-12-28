# For ESP-IDF only. The Arduino IDE does not use this file.
if("${IDF_VERSION_MAJOR}.${IDF_VERSION_MINOR}" VERSION_LESS "5.3")
  set(i2s driver)
else()
  set(i2s esp_driver_i2s)
endif()
idf_component_register(SRC_DIRS "src" INCLUDE_DIRS "src" PRIV_REQUIRES ${i2s} esp_timer esp-dsp)
