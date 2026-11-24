# Compare our pack() against the real SDK packer, then send via SDK EventClient.
import sys
sys.path.insert(0, '/data/local/tmp')
sys.path.insert(0, '/data/dji_scratch/src/robomaster')

from duml_codec import pack as mypack

import rm_define
import duss_event_msg
import duml_cmdset
import event_client
import tools

ec = event_client.EventClient(0x906)  # script_host_id; scratch itself uses 0x905
msg = duss_event_msg.EventMsg(tools.hostid2senderid(0x906))
msg.set_default_receiver(900)
msg.set_default_cmdset(duml_cmdset.DUSS_MB_CMDSET_RM)
msg.init()
msg.cmd_id = duml_cmdset.DUSS_MB_CMD_RM_GET_TANK_WORK_MODE
sdk_pkt = msg.pack()
print('SDK  PKT:', sdk_pkt.hex())
print('OURS PKT:', mypack(906, 900, msg.seq_num, 0x40, 0x3F, 0x47).hex())

# send through the SDK transport (send_sync waits for ack)
msg2 = duss_event_msg.EventMsg(tools.hostid2senderid(0x906))
msg2.set_default_receiver(900)
msg2.set_default_cmdset(duml_cmdset.DUSS_MB_CMDSET_RM)
msg2.init()
msg2.cmd_id = duml_cmdset.DUSS_MB_CMD_RM_GET_TANK_WORK_MODE
res, resp = ec.send_sync(msg2)
print('send_sync GET_TANK_WORK_MODE ->', res, resp)

msg3 = duss_event_msg.EventMsg(tools.hostid2senderid(0x906))
msg3.set_default_receiver(900)
msg3.set_default_cmdset(duml_cmdset.DUSS_MB_CMDSET_RM)
msg3.init()
msg3.cmd_id = duml_cmdset.DUSS_MB_CMD_RM_GET_SPEAKER_VOLUME
res, resp = ec.send_sync(msg3)
print('send_sync GET_SPEAKER_VOLUME ->', res, resp and resp['data'])

ec.stop()
