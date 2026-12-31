import sys

import xbmc
import xbmcgui

xbmcgui.Window(10000).setProperty("lm.station.asked", sys.listitem.getLabel())
xbmc.executebuiltin("NotifyAll(script.lexmedia,music_about)")
