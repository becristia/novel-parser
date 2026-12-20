import java.io.BufferedOutputStream;
import java.io.BufferedReader;
import java.io.DataOutputStream;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;

/**
 * 设备端解密 harness：在 app_process 中加载番茄 APK 内的 CryptManager。
 *
 * 用法:
 *   FanqieDecrypt maxver <libdragon_crypt.so>
 *   FanqieDecrypt decrypt <libdragon_crypt.so> <key_v2> <meta_key_version> <input> <output>
 *
 * decrypt 输入为每行一个章节 JSON content（Base64 字符串），输出为二进制帧：
 *   成功: 4 字节大端长度 n，后跟 n 字节 gzip 密文解密结果
 *   失败: -1，后跟 4 字节大端错误信息长度 m 和 m 字节 UTF-8 错误信息
 * 协议与 novel_parser/fanqie/harness/__init__.py 保持一致。
 */
public final class FanqieDecrypt {
    public static void main(String[] args) throws Exception {
        if (args.length >= 2 && "maxver".equals(args[0])) {
            System.load(args[1]);
            Class<?> cm = Class.forName("com.dragon.read.crypt.CryptManager");
            Method mv = cm.getMethod("getMaxMetaKeyVersion");
            System.out.println(mv.invoke(null));
            return;
        }
        if (args.length < 5 || !"decrypt".equals(args[0])) {
            System.err.println("usage: FanqieDecrypt maxver <lib> | decrypt <lib> <key> <version> <input> <output>");
            System.exit(2);
        }

        System.load(args[1]);
        Class<?> cm = Class.forName("com.dragon.read.crypt.CryptManager");
        Method decrypt = cm.getMethod("decrypt", String.class, String.class, int.class);
        String key = args[2];
        int version = Integer.parseInt(args[3]);

        try (BufferedReader in = new BufferedReader(new InputStreamReader(new FileInputStream(args[4]), StandardCharsets.UTF_8));
             DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new FileOutputStream(args[5])))) {
            String line;
            while ((line = in.readLine()) != null) {
                try {
                    byte[] result = (byte[]) decrypt.invoke(null, line, key, version);
                    if (result == null) {
                        throw new IllegalStateException("decrypt returned null");
                    }
                    out.writeInt(result.length);
                    out.write(result);
                } catch (InvocationTargetException e) {
                    Throwable cause = e.getCause() != null ? e.getCause() : e;
                    byte[] msg = String.valueOf(cause).getBytes(StandardCharsets.UTF_8);
                    out.writeInt(-1);
                    out.writeInt(msg.length);
                    out.write(msg);
                }
            }
        }
    }
}
