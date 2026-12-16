package xyz.secozzi.torrserver;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.Socket;
import java.net.InetSocketAddress;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

public class TorrServer {
    public native int startServer(String port, String path, String proxyMode, String proxyUrl);
    public native void stopServer();
    public native void addTrackers(String trackers);
    public native void registerLogCallback();
    public static void onLogMessage(String msg) {
        if (msg != null && !msg.isEmpty()) System.out.println("TorrServer log callback received");
    }
    public static void main(String[] args) throws Exception {
        if (args.length != 2) throw new IllegalArgumentException("Expected isolated library and data paths");
        System.load(args[0]+"/libtorrserver.so");
        System.load(args[0]+"/liblibrary.so");
        TorrServer server = new TorrServer();
        server.registerLogCallback();
        server.addTrackers("");
        int port=server.startServer("0",args[1],"","");
        if(port<1 || port>65535)throw new IOException("Invalid bridge port");
        try {
            boolean passed=false;
            for(int i=0;i<100&&!passed;i++) {
                try(Socket sock=new Socket()) {
                    sock.connect(new InetSocketAddress("127.0.0.1",port),500);
                    sock.setSoTimeout(2000);
                    sock.getOutputStream().write("GET /echo HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n".getBytes(StandardCharsets.US_ASCII));
                    BufferedReader reader=new BufferedReader(new InputStreamReader(sock.getInputStream(),StandardCharsets.US_ASCII));
                    String line=reader.readLine();
                    passed=line!=null&&(line.startsWith("HTTP/1.0 200 ")||line.startsWith("HTTP/1.1 200 "));
                } catch(IOException ignored) {
                    Thread.sleep(100);
                }
            }
            if(!passed)throw new IOException("No successful local response");
        } finally {
            server.stopServer();
        }
        System.out.println("PASS: Android JNI start, loopback HTTP response, and stop returned");
    }
}
