"""Restore the pinned Wind/PSP snapshot and optionally complete the benchmark cache."""
import argparse
import re
import csv
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = "SpaceWx-Wind-PSP.zip"
SHA = "928f461e5f68b793fd76b22a7d2059b63cb8d1a585cea74406b745464269ce7f"
URL = "https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/dac2f03223aea9bcaf91ca8d70d7329607acb2d1/kits/" + NAME


ZENODO_DOI = ""
# Generated from the frozen archive. Check the cache even without a local ZIP.
LOCK = """6c1b9d4c4798c63599f66776e8778a082afcbd4beb4ed297e27497b8b6b6920f D1/wind/201001_wind_mag_1hour.asc
583865339ac5ffa6b5b695fae66b2dd1f1d606e7c0f9c28fc05581de10b1e9e0 D1/wind/201002_wind_mag_1hour.asc
352cca192f544566311832070a613ecf895d9cf30e0543d07d6307969c857e00 D1/wind/201003_wind_mag_1hour.asc
18ec4145e589dfdfbe0a7c6d57abcfd812f2e034a699549abe8e83f340da8fe9 D1/wind/201004_wind_mag_1hour.asc
552504108010772ddc65c28b4e98282e5a74439dd4bd929a4d5c094d7dac2ee6 D1/wind/201005_wind_mag_1hour.asc
343fdb58ede5fe4650cb34a6743302adea6dd2ac08d07093f772967e99043d85 D1/wind/201006_wind_mag_1hour.asc
375616a102318650fa77275a68fe77f1d16a842cfb3d9329c16738907ce42103 D1/wind/201007_wind_mag_1hour.asc
7f369349b8a4c0909e3ed1c4ca0f11249a6b268e6641cee2db40f828048261b9 D1/wind/201008_wind_mag_1hour.asc
5d8dcfa9d355a8e822af2dc85a28f390048a2ed59bccac2aa0c2dc8e6022ec0b D1/wind/201009_wind_mag_1hour.asc
82586c311c4e4159d838a428cbc3ccdd2af013c3293c4340dee370b95bc097c3 D1/wind/201010_wind_mag_1hour.asc
fbc75ac7787f5eac4adf4cd93a38b4ba2e96b38ab348b2cdc94c2ece84ff23f1 D1/wind/201011_wind_mag_1hour.asc
55dbb84905753010b3d4bf9fc60e98d8156c38b1277725b25f756528d50cb0c1 D1/wind/201012_wind_mag_1hour.asc
3a5fc53d2cd16734f5c6abf4aeb40e35e960eba858cb845b208a15896cf29ead D1/wind/201101_wind_mag_1hour.asc
cbc7bd47997c7dcce373b362de6173f519f480f13f08492deb0e518208a49450 D1/wind/201102_wind_mag_1hour.asc
4f81b96f6eb858193a8d2556dae7372a1ba2e71376b25ce76bd2cd2a974f066e D1/wind/201103_wind_mag_1hour.asc
51285fd4d198690e1c634b904822b6652f8d591c93137b0b8d9e0ab65831eaf3 D1/wind/201104_wind_mag_1hour.asc
c62a79b76136ed12aa7b9e180003c9df2a16b402011173252e5d10191d3b18d5 D1/wind/201105_wind_mag_1hour.asc
dcb3ea9ea37d847c75c6f24daaa7020c2206f40f2fb5ff7448994a85c74247f0 D1/wind/201106_wind_mag_1hour.asc
a926d6a5667e40cce0774295a85f89fe22e208b93f5cd123cfdf0bf8db7bac4c D1/wind/201107_wind_mag_1hour.asc
14ae3537dcb3c32f052939e1098387e2135ff32e231b8b7ad71d6a4ea223e420 D1/wind/201108_wind_mag_1hour.asc
0fb526e86992cc53bbe035e7d20cc60304778a6ab62306090125b304183ae57e D1/wind/201109_wind_mag_1hour.asc
c0936ef52d728165a4223f3e6e4834184c048db39539aee86dca4b2a672a2bc7 D1/wind/201110_wind_mag_1hour.asc
0ac59d537dc4c1c92152aa7db9dfa9d45d47c3e8347c8887be2b3aad47c59909 D1/wind/201111_wind_mag_1hour.asc
fa5373337a159f7a20a7e13503317ce81a7e308f742988c21a43317ac6c1a996 D1/wind/201112_wind_mag_1hour.asc
df1265f53bf5a307c65098a038558c3a6bd741671d6873201d0c1c94ee35283f D1/wind/201201_wind_mag_1hour.asc
b5a4c404e55dc05e7c91d6c738630e32018cc68dd12446277c8fb9e61277a9ff D1/wind/201202_wind_mag_1hour.asc
4eb098a064b971a38a8875374c7c46e12f3332a3b6cf83a10b73ac921559ebfa D1/wind/201203_wind_mag_1hour.asc
91f2e739945cee00c01b0a4dc46a583f96156b05cbfef4f2b33c1c742864d9b7 D1/wind/201204_wind_mag_1hour.asc
3f951e1fb1370da466691bf0978b24d9964b3bc96e44323beba590308105631d D1/wind/201205_wind_mag_1hour.asc
7a2e9b1813439c6b608114017623af97e555883ce5fde4c6a0677239c455bbda D1/wind/201206_wind_mag_1hour.asc
3420ec815b91a102c91dbd0fe6b1f946cef0caa212017d2b563a923af6b50098 D1/wind/201207_wind_mag_1hour.asc
431c35eb25c0cc412ca72af320e44158516648c4912db7c89d83c260168a0e45 D1/wind/201208_wind_mag_1hour.asc
fa900f05840e5f980d2814656a6da93d9604d0fd9aa6511915eb8b55bf38bdea D1/wind/201209_wind_mag_1hour.asc
bfad97ee8b443943c2dae246e96698f74a347735512071f932fec670b8ea3404 D1/wind/201210_wind_mag_1hour.asc
9306d2b54b2b33d6443ff7bd6e8e1a2f77f1119b03bf19358e086521e66c9b66 D1/wind/201211_wind_mag_1hour.asc
4c8b84bfc03c7ee8704ae646c16b5cd19740fa092f04431e7723c12289741107 D1/wind/201212_wind_mag_1hour.asc
561d6f4b4c2959b1b34cce33455c8770fbc2c0a03004f94089413b7090d9dcf7 D1/wind/201301_wind_mag_1hour.asc
b8d54755f1e855c9f382e8e78ea5030e6b76cd2d2f6a8ea7a0da597791d4d1ee D1/wind/201302_wind_mag_1hour.asc
a51f6b473569f0880f4697beef51ae0952512122977203d2b5db91f573dae4be D1/wind/201303_wind_mag_1hour.asc
c1095e1024461a6b0e38889d64eff8747b4cb80318de1fcbc840494355b55fc0 D1/wind/201304_wind_mag_1hour.asc
77e57c99b06a9c0e3e646f7d1b690b7d1f7eac479d31f3d5fdbd7325e83aefad D1/wind/201305_wind_mag_1hour.asc
6b77929d90e808bcc852832fe6dacea7454cadd9a3e44447ac44deab7aa349a4 D1/wind/201306_wind_mag_1hour.asc
2c3fc17f695330a81a04880abfb444673b5e58c3a241055ab057dae534792f19 D1/wind/201307_wind_mag_1hour.asc
0c1dbb3d56b36eeb8a462c0be03bdad32afd11636979a3b471db11ef7a0f3c94 D1/wind/201308_wind_mag_1hour.asc
4a29dba110040874630d5ec8c512ca050cfb07dc895dfa16ace6024e44c72c4a D1/wind/201309_wind_mag_1hour.asc
ceeb1b88f33a0124d8fa26b52af85100cc3f3ad493396ca793ffcaee4ebf6a08 D1/wind/201310_wind_mag_1hour.asc
86b18d2f62d148e73f017575e6b58253611c05f21f18a54d474f790437bece6c D1/wind/201311_wind_mag_1hour.asc
248a1fedac1ebc5ec51d5082951c4b6044dc1ba04c564aba5e942c0182286418 D1/wind/201312_wind_mag_1hour.asc
fddd7244719eb437ca78eae5c3c07f3fe07ca4c7f2cb8c02480b7e6a344da18a D1/wind/201401_wind_mag_1hour.asc
40dd44b8a91adf535cf1b0c57bac767c036ac521ef01c6332233a8169676591a D1/wind/201402_wind_mag_1hour.asc
c6c1ad307188842828fdaaa19b0e896b9d2b719f102bbbd850befb9cc29fa43f D1/wind/201403_wind_mag_1hour.asc
5e9747a5d35f857683ce2bfb11e4730dfa9f3749bbaf1c17f49c421eec57e726 D1/wind/201404_wind_mag_1hour.asc
8240689dbd70989678bb0152e93e62128fcd89e278555904ce206b99b1c11a3b D1/wind/201405_wind_mag_1hour.asc
2519e1178dbd6f9291f21b398e7c73d5694260a6e005a22d453a1eae5293cab1 D1/wind/201406_wind_mag_1hour.asc
d2e13f163876ac776bcaf9bf05e02ff785596e790bf1c863f53fcc3115a5829c D1/wind/201407_wind_mag_1hour.asc
3897a799a66e0ae1756877c8995460fe4abb107814138687cda65f3b2f249187 D1/wind/201408_wind_mag_1hour.asc
a498adcaecfc2c51bbb7fea659f0659d91cba1a816572d834f834bfec0688d74 D1/wind/201409_wind_mag_1hour.asc
97c264e0b1eb3fdcb4566d01dcd446714a42ea44d32dc69a2d65f85f7260ad63 D1/wind/201410_wind_mag_1hour.asc
00e4660a51073001809e0d5fd392ad19656aea042a0476003688656fdfdc6429 D1/wind/201411_wind_mag_1hour.asc
2068df5855f3158f1ecc7507e375899d61a6f5090eda388fc310be611eb752b3 D1/wind/201412_wind_mag_1hour.asc
ff148e4dabc3e7c9616e7ebca86a8c40299c0931426f801cf0941ed480e6eb52 D1/wind/201501_wind_mag_1hour.asc
4a595e04260dfde3e5919817df43de783583736a55e1bf1950dfd74d77b0674a D1/wind/201502_wind_mag_1hour.asc
f3ced0d24e71381acf58c3b7ffbc61aede33f6b03970cc64a06f58c5a084881a D1/wind/201503_wind_mag_1hour.asc
7427b7a6b33e2ff4fd187ed318cac2a19988887635d422888dc51c41c604b5d8 D1/wind/201504_wind_mag_1hour.asc
863b4d7cdbc0ff51635ee275d30be5dc20282136c45e234a3ed2911ceacb82b1 D1/wind/201505_wind_mag_1hour.asc
20d5accb3e9b54883a2538c5de39b87a27dc281fe8efb5837d51e66f0c47f7ae D1/wind/201506_wind_mag_1hour.asc
109540db2476b8899d24f15ba6006fa3bf6b15019cdae6b40cb7a6d7722eb04b D1/wind/201507_wind_mag_1hour.asc
71d15d7844dff59052149dcd7f789e7cf983acf91f8f93cffa8fc25fbd138020 D1/wind/201508_wind_mag_1hour.asc
32444b8de9d263d1d2bcbf0eed65b88514e6c37b964f021d1486916911cd9031 D1/wind/201509_wind_mag_1hour.asc
95dd316b2422f1d5bfc6471cd5028f42c2547f65e4f6e22d3bdfef266b7d74c5 D1/wind/201510_wind_mag_1hour.asc
7a33b3c1c89ff0dbc15231d9108ba9619f5765543f965f7455a3489eee62e780 D1/wind/201511_wind_mag_1hour.asc
fbbe854383d19f300e8781b7a61a82482742517ba4c9200bea87144217fdceeb D1/wind/201512_wind_mag_1hour.asc
e5fb88875758732795452f6db8f36070c36e292abf8a387c66486d4a8a790543 D1/wind/201601_wind_mag_1hour.asc
ede0f9034aaf90d32987765eb8372a7dbf966327f43b378c0d80f38ca88d11ee D1/wind/201602_wind_mag_1hour.asc
30330dfdb8f8d22f2bbeb05885d1a559e03fea186760ba29cc09dc325079b96b D1/wind/201603_wind_mag_1hour.asc
ff48ebf39b97fbafdc4489548c34841ac51ce3bc1591f9868c96e772d4965f2e D1/wind/201604_wind_mag_1hour.asc
14d6f5d699dbbb085119a07185f42ec3fdef22f167ad5f71c9c11cd1b8aefe28 D1/wind/201605_wind_mag_1hour.asc
617ca3caa1b345b173421fc0deacdafa463929b0a5c52042cebf067550308f0a D1/wind/201606_wind_mag_1hour.asc
93cbf069b1de66b9178fd3aafd7982829c66650445a99e77ca99944f597c171b D1/wind/201607_wind_mag_1hour.asc
2b8d862b58bcec6c656173ec6dcac11a333e812278f9c99960b8cfae5aadf39b D1/wind/201608_wind_mag_1hour.asc
7feea0b0346dd23e8ec9d69611307112a71b89de99e78f45c59420afa6a9fb86 D1/wind/201609_wind_mag_1hour.asc
831cb54216c12d422e0cf4ad73849dc54b992c79d6443902f3b0b56813d49121 D1/wind/201610_wind_mag_1hour.asc
924b5f1bd37b29d9a5242caf447ebc1fcab823c4ee1430776e91119c82c93fcd D1/wind/201611_wind_mag_1hour.asc
627a381bc7b061684cecbb8023eb7b6ed7f69f36012c7e5b0e3da863cd82a573 D1/wind/201612_wind_mag_1hour.asc
acf9d20b9dfe10b7499a315049aed56f048bc6d6b786c3f8582784eda2c4cd1a D1/wind/201701_wind_mag_1hour.asc
5ad23db9bcd87057cfe21b6ce97f75186a8a1f327c6f8cf24d43658d9fc04d20 D1/wind/201702_wind_mag_1hour.asc
f0536688c08e3121175a1bac36147ea99325202dac2f5fa06035af873bc76966 D1/wind/201703_wind_mag_1hour.asc
e898a4bf6336088ba50ec8f76ed63ae59b1a51af8a5f0dde8672d57b55c7a83e D1/wind/201704_wind_mag_1hour.asc
ab63fc2742e7583b9bb782290f4ccc72f9690281e87d83f92c293893a4d78f35 D1/wind/201705_wind_mag_1hour.asc
336ad58f37405f7236e191b0537dd9297b4a6a3ce690e330c69b900d47f02457 D1/wind/201706_wind_mag_1hour.asc
eafdb725252a768a6dc078cb4e9fd128224d99c05d6a4c341ac7e9036959df40 D1/wind/201707_wind_mag_1hour.asc
f372dc3dbd15fa68ae0d02c5c6b372234ac52f52eb794c04d172891e738901df D1/wind/201708_wind_mag_1hour.asc
7145a371203cb07244b38941a063e8050a5edd2ed587726e95649cad556f3534 D1/wind/201709_wind_mag_1hour.asc
a0afd23d6f7dfef44276c7be8249badac0b68abb9ec417d79e422227c87a25cd D1/wind/201710_wind_mag_1hour.asc
b70522872fb07b8ec24adedd13bc7bc3cc47d60561d533caa9d0fc7ee2ff26a3 D1/wind/201711_wind_mag_1hour.asc
32e6afb402a372f45704ac454daa673f5459698f5b8b3014f93acfba0b1a2ac0 D1/wind/201712_wind_mag_1hour.asc
d984e0d63b1192ab8c3d592a4750ea45849c779674c49d96502929cb05cc7dae D1/wind/201801_wind_mag_1hour.asc
f6f4ce8acbdeaa400ff9761a67789b3ce1221958de4fd7c8d48973773b7184d8 D1/wind/201802_wind_mag_1hour.asc
e5b17685e8bc1321ba674b63c3137d2aee490940e511c1ba89ebfc7aa84e4341 D1/wind/201803_wind_mag_1hour.asc
40789dd21d262b945e895ca57d287f510237ea487ede02e1c6998067a3d31317 D1/wind/201804_wind_mag_1hour.asc
c6c4bb5d5f00e062422ed33c37b4b778ab9a940ca0b2ad750ab2478b3920e6c0 D1/wind/201805_wind_mag_1hour.asc
b441b8f459fb297a76ed85e384c8660f650506a4c14e4adf7a7dc4a3babe0cf1 D1/wind/201806_wind_mag_1hour.asc
f2d8e5b9968c96661628a6d86495daf79d5ba39f7ae9d69a029d5e08b8699923 D1/wind/201807_wind_mag_1hour.asc
8867aaa7edd4c67719cdd5177995dda8f782fd52e58ebb4fad82ad8cc34c900b D1/wind/201808_wind_mag_1hour.asc
985b06ebe74e9cc7c35bb7ac938e713ea8c79a294e3455821a13936e41cbc55d D1/wind/201809_wind_mag_1hour.asc
32d882914e5043a84c7c55467d56044ab82a91ae518354f979c10ebcb2612c15 D1/wind/201810_wind_mag_1hour.asc
a99c99164c9f797e2995cb7127019a93f7a8206b48ddf9f31a5dd127091b8e9d D1/wind/201811_wind_mag_1hour.asc
4398532e011e4a8f16ca2efe12d09f9fb85ed0523a0e70459c43d68d14abbd9c D1/wind/201812_wind_mag_1hour.asc
bdb97c00628d36a3a15268dd427fad0a9268b961967d13c578f6d9070fd3662f D1/wind/201901_wind_mag_1hour.asc
d852525f77147489f5f59152269ab3d97c3b705e17fb52dcdee0ce1205fec0ca D1/wind/201902_wind_mag_1hour.asc
26e62c8776543d7f9b37911bef42bae4a18551e32ff0903cd1138e5846be6567 D1/wind/201903_wind_mag_1hour.asc
70f1256feee4c2393339127272fa96ad3ded82bd81a74da0c6d8493e1f8dafcb D1/wind/201904_wind_mag_1hour.asc
6b2b47e1cbf2342d211e4ed627107b265d1e4a9004b587452f2b1dbb82e98634 D1/wind/201905_wind_mag_1hour.asc
18ca158a0ecb2988c7282c1d0994b18ae3b9b0447fb7263bdbbc07369ad2a9bc D1/wind/201906_wind_mag_1hour.asc
1a14bbea4f010880df79632d02bc28f1fb047accd62b15012d1c33b9f2289162 D1/wind/201907_wind_mag_1hour.asc
24971a092260413e24be2e6954bd9b84e67bfc2df172f14fa2febde989de57f5 D1/wind/201908_wind_mag_1hour.asc
f97c638de40344c241b2574155976786337f56bace4cf37db803336522c2c9e9 D1/wind/201909_wind_mag_1hour.asc
b63ee1c492bf28eae3e4e2a6145a6b068a1f3d717806d23dacef5b9b2f0a6597 D1/wind/201910_wind_mag_1hour.asc
17a40f70f0fd96525036516bf5add01e40c7769c765effc75a24575c98ea688b D1/wind/201911_wind_mag_1hour.asc
da6c80ad70517f108d79ccd49dce3a1cb8e8ea41c1104772c2a3234cfd7016dd D1/wind/201912_wind_mag_1hour.asc
b9f0592c347bafae664a50d77a47b7d6460def76f108fd93f5a54c066b9d0816 D1/wind/202001_wind_mag_1hour.asc
c8075a02f3de855008aaf1ae157ba8d84e1208d56fb04a558898b336e12db88b D1/wind/202002_wind_mag_1hour.asc
97b30f5ed2288a99438351a48130b05441b6f621d85741f364650591ac99a904 D1/wind/202003_wind_mag_1hour.asc
7e6135458e4be86c742a7bbfb083808d84eb99fe295db8e3a720ac3debe3f8bf D1/wind/202004_wind_mag_1hour.asc
bcb66055c0cd70bb8927d058869cf442abae44a290158c476b13016a21dd760b D1/wind/202005_wind_mag_1hour.asc
cff1ff40b5889a1039292db5d36c09299e7eb45191ca40f11d98d43d48861bad D1/wind/202006_wind_mag_1hour.asc
2635c803fba868e405179b098654f619442512e710d04e4855616d361251ca64 D1/wind/202007_wind_mag_1hour.asc
edbd5f186026aa03b0af7ac9f64fbaa08a39c7283c32e3c17f1b7299cf568cfb D1/wind/202008_wind_mag_1hour.asc
2c61dd1417025d71f65c1c02377a923200636f47a5437416d196cdd5f7a1ea7d D1/wind/202009_wind_mag_1hour.asc
082427cc59d5c374c32ba577c9e3d0848c2a7c9a078780ae7ee6776b9cd6d27c D1/wind/202010_wind_mag_1hour.asc
76877935229749dedcf0e3c1829ca4b02454fe26811ed781a18f42f938bf52cd D1/wind/202011_wind_mag_1hour.asc
0287b8ef567f34485a4c96bb9a855899941eb9772434f19b50781578c6bced2d D1/wind/202012_wind_mag_1hour.asc
ae025b23f59a18784db8b2de1759e9990347e9a26945e077d512152c800e3368 D1/wind/202101_wind_mag_1hour.asc
9067c5e5d3b9ce660f8fc321ec7cdd9410c1b5f32ef65ea985549452f2dc1dc2 D1/wind/202102_wind_mag_1hour.asc
d9d965fd7a5a97d54cb60e3c887cf9bc2a46aaa2e50adcc371a66e6557a231ec D1/wind/202103_wind_mag_1hour.asc
7b73fa2834d01aa3159b87d9cbbe3ad247c3299d29affe248803f3c0e074c0f4 D1/wind/202104_wind_mag_1hour.asc
475eb699f4aa65a91c3180d0577b9fb60803965d42b29ddbb7c0a5bfdeb7a239 D1/wind/202105_wind_mag_1hour.asc
ddf90eef11ba7c3d495e0a5b4231e0248b37a8b8ce03e311ba5f9a778419bb7d D1/wind/202106_wind_mag_1hour.asc
d9da4486f041b870cbfeb16d7cc54aacc144114476ba8c684c68f07e6732590e D1/wind/202107_wind_mag_1hour.asc
895099be62ca1bb979aa362457597e7d8c977eb6d4327963976f54b93277ecd8 D1/wind/202108_wind_mag_1hour.asc
239b139acf75998a76d783842412c5e3b527317e52ca153a4153ee3d4631661f D1/wind/202109_wind_mag_1hour.asc
d0653914e41b94dd461d369520bba06bfc996a0e5ae56626f13c38d83594bd8d D1/wind/202110_wind_mag_1hour.asc
55f511765183f96fd0d10ededc206ba51a2b18dddac60bb7e29a87fe2fa76e76 D1/wind/202111_wind_mag_1hour.asc
cd20aadcf46b9a67fc917583b112457642ac7f5fdaaac6b1baad9fa9d4556d0f D1/wind/202112_wind_mag_1hour.asc
d6222303eaacac419d871cf76eaca3bc1997982041e475ed21d765b89dfc9826 D1/wind/202201_wind_mag_1hour.asc
5fe69874f79256388b6ed9f759a16c825710bde845f588e828980d281ee03077 D1/wind/202202_wind_mag_1hour.asc
03feafa7f1d5a6d01ff4c08edb74f70b33f683d54afec6520df743549fae3617 D1/wind/202203_wind_mag_1hour.asc
4e2522807914b3b58afa840be2f344634b55d1ecbe8eb51152eae82f8931bc92 D1/wind/202204_wind_mag_1hour.asc
5e8c8740634c3847f1db7c66a33f18fe92f163e567623bdb59fe42a29f5f3eb4 D1/wind/202205_wind_mag_1hour.asc
5e70b84a85e745806fd6c0d10d1875a50d05be46efa84d4598a2e6dc25a30014 D1/wind/202206_wind_mag_1hour.asc
e6cc3b038caf592d7508f25fb4fc07ad5f2aa5189e871cd16f9789fa50b00bd5 D1/wind/202207_wind_mag_1hour.asc
e1ef0466716e4216eb6d43fff464e662245b20ee72fc3ea897df97aed2fe4e4d D1/wind/202208_wind_mag_1hour.asc
1a43c32193b65f69941567a80f0b6633cfaaf314e13afffb8cbc5a8d751acee5 D1/wind/202209_wind_mag_1hour.asc
727bd1a2f8156c782bb884cb50c5191c8f75d93815c4cf9295702d0958cc0ae6 D1/wind/202210_wind_mag_1hour.asc
71ec0fc31e269ddbc2d337b63c0de2e1edb0471a6ff5d4bbb6975009c73adc76 D1/wind/202211_wind_mag_1hour.asc
36fb0dc03038cf0071c1109d63d5be0c2d54372ab10d06f3ad73943881c7bee6 D1/wind/202212_wind_mag_1hour.asc
2ccd2065abe1e677c9637e5148f8c5e1de75c6652152ce2f168a334896c04cf1 D1/wind/202301_wind_mag_1hour.asc
a0b94b9957602812ae231781b74b7e2872045dcdee07f35b7b7cd81af8b3bbc9 D1/wind/202302_wind_mag_1hour.asc
96edd3cad92df79b65501220ab1c80334d2408785bc4198658606292aed7ccf0 D1/wind/202303_wind_mag_1hour.asc
591510d075ca3e40fe20c1b3aa09965c2cbc557f2aa7546d2785c40cd44e89ff D1/wind/202304_wind_mag_1hour.asc
1cce260e1c731c482e535dc0ce5c17f379ec486a367e7a9b7b970277c78bac87 D1/wind/202305_wind_mag_1hour.asc
9d30b05846a9b946925b06c0551f269482d2b6b2490ba17aa792a9605744178e D1/wind/202306_wind_mag_1hour.asc
f83ffebe6c8165564d0623f806920787040144a5fd0752ddf24b6e66d74db0bc D1/wind/202307_wind_mag_1hour.asc
531c0feeea1a5d1018e7e4261f08957d0bba91b54a67a6440e2774006affc13b D1/wind/202308_wind_mag_1hour.asc
eca5cec0a5795a562d5a9b294cee598a6e97742a3da3fc47ff5afe8e6a18f9ea D1/wind/202309_wind_mag_1hour.asc
3a7567951cd705c74b7f9642b0ace674138db24d217e8d96fe022dfb262f1024 D1/wind/202310_wind_mag_1hour.asc
b941dccf184d4f4638fe2873346ea889d28286cf050a05e2cf78bae14b2139dc D1/wind/202311_wind_mag_1hour.asc
2521c54cc49308aa99e0b33981d605f57b5f496b1cca7230368b64b9a7646e29 D1/wind/202312_wind_mag_1hour.asc
bf82057ed50ea26f688bbb336da0e227dd3d59caf7e023abcc31bcb5af1c8eb5 D1/wind/202401_wind_mag_1hour.asc
65ea0bd5515d6e7affa0d23f41497cf68bdd981dc4b196f6dcaee0874925e4d1 D1/wind/202402_wind_mag_1hour.asc
d19ab3ffddaf18d34958d0468048245743afee5ae28cceed588974a5663509ae D1/wind/202403_wind_mag_1hour.asc
13cc1b70bccf0f7ad43128be9aea70094663e37fd712a2f5cdb33da884ff3523 D1/wind/202404_wind_mag_1hour.asc
2fd4f1756f62e2bb6a381ea79bcc2791fb95e036094c5570822d80b972fdc050 D1/wind/202405_wind_mag_1hour.asc
8853493c54262d65b1f945f55011e280352692473215c1691c55a427ef63c0c6 D1/wind/202406_wind_mag_1hour.asc
5d88882b7a505f849596e427e6a11ca2995d14484b0975e9d75c8398a20af66d D1/wind/202407_wind_mag_1hour.asc
6e3766f81b61cc870a990794e34e68ff26cc3dd370f4190fab951f653906f965 D1/wind/202408_wind_mag_1hour.asc
230a75d033fdff2c9e20412b3ac44f77876775d2037a0f91fca2e6fde1228cc2 D1/wind/202409_wind_mag_1hour.asc
85eb90dd435d377a21e07225a86e22a479fbc91cdb1de366794b3ac8fbcd02b6 D1/wind/202410_wind_mag_1hour.asc
c994d286589a5d33c1cbf26e417c7ace817ec32bd6a491d1bba20e9bef82d02d D1/wind/202411_wind_mag_1hour.asc
d5ec74d5ac3cc499287b271518d570fb17e23f7a5e6a1563bf59cac7d0231aef D1/wind/202412_wind_mag_1hour.asc
3264b86f76724c7d178ee0c29caa5e07a9e0cab4077f00cfa9c153a91cec6187 D1/wind/202501_wind_mag_1hour.asc
99ecbdf2f1c6321503c99938f66b93b9317e4a434d2464285acc9634c00e5f2a D1/wind/202502_wind_mag_1hour.asc
d1c05f47d7429d40ebacc2b37dbf852dd02af942642dedac6a33568522c31502 D1/wind/202503_wind_mag_1hour.asc
fbb9c91624743a6832da942c1c05a643971f21637568ed28cbe7e9e6e73bc706 D1/wind/202504_wind_mag_1hour.asc
5f306d7d00a565f622a28cf015b1721ddf7d4d5ac430a02f0f190254814cee19 D1/wind/202505_wind_mag_1hour.asc
b496ca6cfaf86ff898bdd7ebeb9c80c7945861394b8e67e907d7bc7906434bed D1/wind/202506_wind_mag_1hour.asc
e7f12e5e02b51c97090c0ed7f60d6b847c780f7cfa41b6f23b9f9658a9b8d67f D1/wind/202507_wind_mag_1hour.asc
f314b0f80741fdf324870f8a0d83153f4b7a6d2dac753af89cb7260c658398ce D1/wind/202508_wind_mag_1hour.asc
8e03d1ee562f6fef081f02b48479c8180ae04fde7d49b5d8ad412a159893843e D1/wind/202509_wind_mag_1hour.asc
434f4e44a9485cd1bf8b5134f6219318a980c9fb961a2ddaa51ab0a857cbdfae D1/wind/202510_wind_mag_1hour.asc
17943c5bd9efa6855887d2e1d884951e468c9cb25e23c5691f94855cbc1d45f7 D1/wind/202511_wind_mag_1hour.asc
ebbebe48a81c96e607992ab7d10a94ce6f03d97661d988078e90c75a0fe82d65 D1/wind/202512_wind_mag_1hour.asc
3b4c2c471d96ebf966c3d8214da06625d01573b5757d51114046427431bdbbaa D1/wind/202601_wind_mag_1hour.asc
82fdb9d773293d71f6dd45d2799755c66cce4e39053d648addb3dafed30955bc D1/wind/202602_wind_mag_1hour.asc
b2f3736e5f9bc1ecedc013ec75da4a9725d9f015d0685c49f4dfd69127788f4b D1/wind/202603_wind_mag_1hour.asc
dccb45ffec93ae66643d7bb879e2b9b3bd0d02963e35744954a6ef258aad8bdf D1/wind/202604_wind_mag_1hour.asc
754994d2613c5bab4f9c7ffea5d2ce5a490a1dc6116e04ffb11b1d92539ae4db D1/wind/202605_wind_mag_1hour.asc
2026d843dff036f9206a519b88c4a7802ff4a7f5a30e458b7eb8c15c3b93eddc D1/wind/202606_wind_mag_1hour.asc
0e03112f319ed5d3585a1f1ea55c743827c72b6bfc857a2ea0bf98b109f9b4af D1/wind/202607_wind_mag_1hour.asc
4f43b7fd4366cab080dc71cb8ab60aadbf72f7c6f9ce78e44721979efa61b753 D1/wind/202608_wind_mag_1hour.asc
01a377b2a0b67d506f20b8932e325f0da3b617c423fa57eb8947db6f51a29aa8 D1/wind/202609_wind_mag_1hour.asc
f813194c8222e0c95f3ab4ca515d55e9e366e8a99952232205b97bf0b2ad0be4 D1/wind/202610_wind_mag_1hour.asc
b313e3e60f483c97e141dfc3d658cb0af3fa0752057fbd2fabc2a296d32b2a1d D1/wind/wind_merged_hr2010.txt
4a1c08823638c3e8b9d7c154d99e7669c1f1b7580e32300bdb4f5c8dcfbd222f D1/wind/wind_merged_hr2011.txt
b6894a5228c35d426c7045e3ff22b21917d5ef70cf1a36cd4ec8e92f5f932c34 D1/wind/wind_merged_hr2012.txt
e0168b5a7d0438d7dd08f2ca045a878eb4b46448352a022689257f6cbfa32030 D1/wind/wind_merged_hr2013.txt
f447d8a7db17022596c03ecd3bf0f09537b20e1dd31bf14e9598140c10b3c05b D1/wind/wind_merged_hr2014.txt
bc871aeca2c356dc79f367439230d82ddfc7cfd457adaf7bf419ef5148afcdd4 D1/wind/wind_merged_hr2015.txt
d3a3d512ec0fe777f811267511d8d16c9b9cac40eab8aff1050e73607911aa13 D1/wind/wind_merged_hr2016.txt
18909e2ace9e11eae3257eadd34527b853b1bc936340f905ff875d7d49ab8b46 D1/wind/wind_merged_hr2017.txt
a79410c8909a1853f7e35c0ee6e8097bbbfdc6a979dd700656c618b381f693cb D1/wind/wind_merged_hr2018.txt
b0c0b2a57c868f0c168413d051368ee379dd131d83038cf8b15f37acdb3156ed D1/wind/wind_merged_hr2019.txt
925102b69350d1e21b2f028100216e2cec52a27e6d1cde69182cf185b6bb0389 D1/wind/wind_merged_hr2020.txt
7316d6caf437e5eff5198349dac21ff4744362fcebca2c0eb3552afe9ffb697b D1/wind/wind_merged_hr2021.txt
2cff4975c9599c5f78ff2aebe3c4736281f868e3a9d79c629ed451edd296de0f D1/wind/wind_merged_hr2022.txt
32089e3c5b6210c675f1844f3333296ac73311213b446e29e5f242f7551630f1 D1/wind/wind_merged_hr2023.txt
d74ce8ea7be56da6117c4059def1c0807c6f9c0085d6a9fc06dc816ddff8f920 D1/wind/wind_merged_hr2024.txt
02e708c53687b7ca86871e10b3ae66565f5048d282f9d9b639778220fad585af D1/wind/wind_merged_hr2025.txt
9797b2e581f393ca2bc4ef44d802aeea1b71b4359a6d4d19bc1ed9bf25104c12 D1/wind/wind_merged_hr2026.txt
f691df6a56818f9e3912c2b3b2e0eeaa4958edc8725d0fda0955b94e992540ea D3/psp_annual_2018_receipt.json
fca0c1a35297e97305997a603b9814e6175b0d577802b8adc6abcbbab7b466fc D3/psp_annual_2019_receipt.json
d86752d5d62826284123e24dc0a7d5727ba07a1f933d0491a2a2991d0e26bd3e D3/psp_annual_2020_receipt.json
e80f8be132ddb512f2194a60089b5e6454cc7ddcf2a2670671ad9a257ed2751d D3/psp_annual_2021_receipt.json
978370e668e4ce0bf68964a02f834de927ca31656f3d9a5226c73ac8ddbb8b0f D3/psp_annual_2022_receipt.json
d46152c6c0731d2d51f90573ec9bf0c155e4db3ab900e6f888c211dca8ab571c D3/psp_annual_2023_receipt.json
07fbaaa6fb44710fc738ce7df9ae925cc32d8f44aee0a2c5948baa59f4aab73f D3/psp_annual_2024_receipt.json
58aead382f5826abd18cead1a857de5a208b88c763fa6d0aa2d8bf8808621ca2 D3/psp_annual_2025_receipt.json
af28866d28ab2cc27d6ce8333474b129c010a0940658a6a5983987a3b31c3f18 D3/psp_merged_hr2018.txt
8205f4a4c88abbceead4a212d35724c109fae6ac9e2e89130358b794690d726a D3/psp_merged_hr2019.txt
c51c3afcb5d9a145aaa68d2726837a08c401b2819733a3d10ca9b8c6ede624cc D3/psp_merged_hr2020.txt
4728199b8dfa6fdf2e8ca8faea345f24ab4e25aa193c52826853bfb8c5dcb35e D3/psp_merged_hr2021.txt
c047e026d44bb0912fa83ee5ed8b7a4cc8cb3a4efbc34b54b01de0310e4a188d D3/psp_merged_hr2022.txt
ef274c0140d050fbfe91a18afe42a96a0b4b6b8fafac8260d861c8fcd8e0dcbb D3/psp_merged_hr2023.txt
1cb18bb722d55c65aece84ea83c006df6ee7b40e357687bf34313406ed7d07de D3/psp_merged_hr2024.txt
436dd8e5c76c2054f81c0b91fd4730d97332c32b920372f08a4a975c45815663 D3/psp_merged_hr2025.txt"""


def missing_files(cache):
    missing = []
    for line in LOCK.splitlines():
        expected, name = line.split()
        path = cache / name
        if not path.resolve().is_relative_to(cache):
            raise ValueError(f"Unsafe cache path: {path}")
        if not path.exists():
            missing.append(name)
        elif digest(path.read_bytes()) != expected:
            raise ValueError(f"Conflicting edition: {path}. Use a fresh cache.")
    return missing


def mirror(doi):
    urls = [URL]
    if doi:
        match = re.fullmatch(r"(?:https://doi[.]org/)?10[.]5281/zenodo[.]([0-9]+)", doi)
        if not match:
            raise ValueError("Expected a Zenodo version DOI: 10.5281/zenodo.NUMBER")
        urls.insert(0, f"https://zenodo.org/records/{match[1]}/files/{NAME}?download=1")
    for url in urls:
        print("Downloading", url, flush=True)
        try:
            with urllib.request.urlopen(url, timeout=90) as response:
                blob = response.read(15000000)
            if digest(blob) != SHA:
                raise ValueError("SHA-256 mismatch")
            return blob
        except (OSError, ValueError) as exc:
            print(f"Mirror rejected: {exc}", file=sys.stderr)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def restore(blob, cache, tasks=('D1', 'D3')):
    if digest(blob) != SHA:
        raise ValueError("Unexpected snapshot SHA-256. Get the archive matching this script.")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        rows = list(csv.DictReader(z.read("manifest.csv").decode().splitlines()))
        entries = {r["path"]: z.read(r["path"]) for r in rows}
        if len(entries) != 227 or any(digest(entries[r["path"]]) != r["sha256"] for r in rows):
            raise ValueError("Snapshot member verification failed.")
        for name in z.namelist():
            if name.endswith("_receipt.json"):
                entries[name] = z.read(name)
    pending = []
    selected = {name: value for name, value in entries.items() if name.split("/")[0] in tasks}
    for name, data in selected.items():
        path = cache / name
        if not path.resolve().is_relative_to(cache):
            raise ValueError(f"Cache link points outside cache: {name}")
        if path.exists():
            if path.read_bytes() != data and not name.endswith("_receipt.json"):
                raise ValueError(f"Conflicting edition: {name}. Use a fresh cache.")
        else:
            pending.append((path, data))
    for path, data in pending:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    print(f"Verified snapshot (227 observations). Installed {len(pending)} selected files including receipts.", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--archive", type=Path, default=ROOT / "kits" / NAME)
    p.add_argument("--download", action="store_true", help="Download the snapshot if absent")
    p.add_argument("--fetch", action="store_true", help="Complete D1-D3 from providers if needed")
    p.add_argument("--proxy", action="store_true", help="Also check proxy inputs. Add --fetch to retrieve.")
    p.add_argument("--check-all", action="store_true", help="Verify D1-D3 even without --fetch")
    p.add_argument("--doi", default=ZENODO_DOI, help="Zenodo version DOI for this exact ZIP")
    p.add_argument("--all", action="store_true", help="Download, fetch missing provider files and verify proxy inputs")
    p.add_argument("--prepare", type=Path, metavar="OUT", help="Build all seven tasks and proxy trial in a new folder. Add --all for online access.")
    a = p.parse_args()
    # Older Windows Python may leave nonexistent relative paths unresolved.
    a.cache = a.cache.absolute()
    if a.prepare:
        a.prepare = a.prepare.absolute()
    if a.prepare:
        if a.prepare.exists():
            p.error("Choose a new --prepare folder. Reuse --cache to avoid downloads.")
        if not (ROOT / "examples/ml/prepare.py").is_file():
            p.error("--prepare requires the full repository checkout.")
        starter = ROOT / "kits/SpaceWx-Bench-Start.zip"
        if not starter.is_file() and not (ROOT / "examples/ml" / starter.name).is_file() and not a.all:
            p.error("Offline preparation needs kits/SpaceWx-Bench-Start.zip. Use --all to allow download.")
        if a.prepare.resolve().is_relative_to(ROOT) or a.prepare.resolve().is_relative_to(a.cache.resolve()) or a.cache.resolve().is_relative_to(a.prepare.resolve()):
            p.error("Choose a separate --prepare folder outside both the checkout and cache.")
        a.check_all = a.proxy = True
    if a.all:
        a.download = a.fetch = a.proxy = True
    if (a.fetch or a.proxy or a.check_all) and not (ROOT / "wxbench.py").is_file():
        p.error("For full verification run this script beside wxbench.py in the benchmark checkout.")
    cache = a.cache.resolve()
    if cache == ROOT or ROOT in cache.parents:
        p.error("Keep observations outside the repository. Try --cache ../observations")
    missing = missing_files(cache)
    if not missing:
        print("Cache verified: 227 observations and 8 receipts. No mirror needed.")
    else:
        print(f"Missing {len(missing)} snapshot files including receipts.", flush=True)
        blob = None
        if a.archive.is_file():
            blob = a.archive.read_bytes()
        elif a.download:
            blob = mirror(a.doi)
        if blob is not None:
            restore(blob, cache)
            if missing_files(cache):
                raise ValueError("Snapshot incomplete")
        elif not a.fetch:
            p.error("Supply --archive PATH or enable --download. Retry with the same cache.")
        else:
            print("No mirror available. Checking original providers.", flush=True)
    if a.fetch or a.check_all or a.proxy:
        cache.mkdir(parents=True, exist_ok=True)
        audit = Path(tempfile.mkdtemp(prefix="audit-", dir=cache))
        print("Audit directory:", audit, flush=True)
        def check(cmd, *args):
            subprocess.run([sys.executable, str(ROOT / "wxbench.py"), cmd, *args,
                            "--audit", str(audit / (cmd + ".json"))] +
                           (["--fetch"] if a.fetch else []), check=True)
        check("data", "--cache", str(cache))
        if a.proxy:
            check("proxy", "--source", str(cache / "proxy"), "--reuse-d2", str(cache))
    if a.prepare:
        subprocess.run([sys.executable, str(ROOT / "examples/ml/prepare.py"), "--all",
                        "--cache", str(cache), "--out", str(a.prepare.resolve())], check=True)
        print("Training arrays:", a.prepare.resolve() / "arrays")
    print("Ready:", cache)
    if not (a.fetch or a.check_all or a.proxy):
        print("Snapshot only. For all external inputs, rerun with --all.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
