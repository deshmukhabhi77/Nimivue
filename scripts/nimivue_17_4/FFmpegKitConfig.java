package com.arthenica.ffmpegkit;

import java.io.File;
import java.nio.charset.StandardCharsets;

final class AbiDetect {
    static native String getNativeAbi();
    static native String getNativeCpuAbi();
    static native boolean isNativeLTSBuild();
    static native String getNativeBuildConf();
}

public final class FFmpegKitConfig {
    public static native void enableNativeRedirection();
    public static native void disableNativeRedirection();
    public static native void setNativeLogLevel(int level);
    public static native int getNativeLogLevel();
    public static native String getNativeFFmpegVersion();
    public static native String getNativeVersion();
    public static native int nativeFFmpegExecute(long id, String[] args);
    public static native void nativeFFmpegCancel(long id);
    public static native int nativeFFprobeExecute(long id, String[] args);
    public static native int registerNewNativeFFmpegPipe(String path);
    public static native String getNativeBuildDate();
    public static native int setNativeEnvironmentVariable(String name, String value);
    public static native void ignoreNativeSignal(int signal);
    public static native int messagesInTransmit(long id);

    public static void log(long id,int level,byte[] message) {
        if (message != null) System.out.print(new String(message, StandardCharsets.UTF_8));
    }
    public static void statistics(long id,int frame,float fps,float quality,long bytes,double time,double bitrate,double speed) {}
    public static int safOpen(int id) { return -1; }
    public static int safClose(int id) { return -1; }

    private static void check(boolean value,String message) {
        if (!value) throw new IllegalStateException(message);
    }
    private static void execute(long id,String... args) {
        int result=nativeFFmpegExecute(id,args);
        check(result==0,"FFmpeg session "+id+" returned "+result);
    }
    private static void probe(long id,String path) {
        int result=nativeFFprobeExecute(id,new String[]{"-v","error","-show_entries","stream=codec_name,channels,sample_rate,width,height","-of","default=noprint_wrappers=1",path});
        check(result==0,"FFprobe session "+id+" returned "+result);
    }
    public static void main(String[] args) {
        check(args.length==1,"expected fixture/work directory");
        String root=args[0];
        System.load(root+"/lib/libffmpegkit_abidetect.so");
        String abi=AbiDetect.getNativeAbi(), cpu=AbiDetect.getNativeCpuAbi();
        boolean lts=AbiDetect.isNativeLTSBuild();
        String conf=AbiDetect.getNativeBuildConf();
        check("x86_64".equals(abi) && "x86_64".equals(cpu) && conf!=null && !conf.isEmpty(),"unexpected ABI/build configuration");
        System.load(root+"/lib/libffmpegkit.so");
        String ver=getNativeFFmpegVersion(), kit=getNativeVersion();
        check(ver!=null && !ver.isEmpty() && kit!=null && !kit.isEmpty(),"missing native version");
        setNativeLogLevel(16);
        check(getNativeLogLevel()==16,"native log level");
        System.out.println("META abi="+abi+" cpu="+cpu+" lts="+lts+" ffmpeg="+ver+" kit="+kit);
        execute(1,"-hide_banner","-v","error","-y","-i",root+"/fixture.wav","-c:a","pcm_s16le","-ar","16000",root+"/out.wav");
        probe(2,root+"/out.wav");
        execute(3,"-hide_banner","-v","error","-y","-f","rawvideo","-pixel_format","yuv420p","-video_size","32x32","-framerate","2","-i",root+"/fixture.yuv","-c:v","mpeg4","-threads","1",root+"/out.mp4");
        probe(4,root+"/out.mp4");
        execute(5,"-hide_banner","-v","error","-y","-i",root+"/out.mp4","-pix_fmt","yuv420p","-f","rawvideo",root+"/decoded.yuv");
        check(new File(root+"/out.wav").length()>44,"missing audio output");
        check(new File(root+"/out.mp4").length()>0,"missing video output");
        check(new File(root+"/decoded.yuv").length()>0,"missing decoded frames");
        disableNativeRedirection();
        System.out.println("PASS: native ABI, FFmpeg transcode, FFprobe, video decode");
        System.exit(0);
    }
}
