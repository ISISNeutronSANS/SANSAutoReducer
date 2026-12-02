# import mantid algorithms, numpy and matplotlib
from mantid.simpleapi import *
import matplotlib.pyplot as plt
import numpy as np
import time as time
from os.path import join, expanduser
import sans.command_interface.ISISCommandInterface as ici

folder='/home/isissansspark/Code/MantidTest/'

def reducerun(run,background=0,base_dir=folder,dolamslices=0):
    # set the maskfile
    print(time.ctime())
    maskfile="/home/isissansspark/Documents/data/LARMOR/Masks/USER_Buchholz_263D_Changer_r100461.TOML"
    # set the location of the data needed for the maskfile
    ConfigService.setDataSearchDirs("/home/isissansspark/Documents/data/LARMOR/Masks/;")
    ici.Clean()
    ici.LARMOR()
    ici.Set1D()
    ici.MaskFile(maskfile)
    ici.AssignSample("/home/isissansspark/Documents/data/LARMOR/cycle_26_3/LARMOR00{}.nxs".format(run))
    ici.AssignCan("/home/isissansspark/Documents/data/LARMOR/cycle_26_3/LARMOR00{}.nxs".format(background))
    ici.TransmissionSample("/home/isissansspark/Documents/data/LARMOR/cycle_26_3/LARMOR00100462.nxs", \
    "/home/isissansspark/Documents/data/LARMOR/cycle_26_3/LARMOR00100461.nxs")
    ici.TransmissionCan("/home/isissansspark/Documents/data/LARMOR/cycle_26_3/LARMOR00100461.nxs", \
    "/home/isissansspark/Documents/data/LARMOR/cycle_26_3/LARMOR00100461.nxs")
    
    ici.AssignSample("/ISISData/LARMOR/Instrument/data/cycle_26_3/LARMOR00{}.nxs".format(run))
    ici.AssignCan("/ISISData/LARMOR/Instrument/data/cycle_26_3/LARMOR00{}.nxs".format(background))
    ici.TransmissionSample("/ISISData/LARMOR/Instrument/data/cycle_26_3/LARMOR00100462.nxs", \
    "/ISISData/LARMOR/Instrument/data/cycle_26_3/LARMOR00100461.nxs")
    ici.TransmissionCan("/ISISData/LARMOR/Instrument/data/cycle_26_3/LARMOR00100461.nxs", \
    "/ISISData/LARMOR/Instrument/data/cycle_26_3/LARMOR00100461.nxs")
    ici.WavRangeReduction(None, None, ici.DefaultTrans)
    print(mtd.getObjectNames())
    #SaveNexus(mtd["{}_rear_1D_0.9_13.0".format(run)],join(base_dir,"{}_1D.nxs".format(run)))
    SaveNXcanSAS(mtd["{}_rear_1D_0.9_13.0".format(run)],'/home/isissansspark/Code/MantidTest/RT1_test.h5')
    #DeleteWorkspace("{}_sans_nxs".format(run))
    #DeleteWorkspace("{}_sans_nxs_monitors".format(run))
    print(time.ctime())

reducerun(100464,100463)
'''
Load(Filename="/home/isissansspark/Documents/data/LARMOR/cycle_26_3/LARMOR00100464.nxs", \
OutputWorkspace='LARMOR00100464', LoadMonitors=True)

w1=mtd['LARMOR00100464']
print(w1.getRun().startTime())
print(w1.getRun().startTime().to_datetime64())
print(w1.getRun().startTime().toISO8601String())
w2=w1.getRun().getLogData('Bench_Rot').times
'''
