import java.nio.FloatBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import org.lwjgl.BufferUtils;
import org.lwjgl.opengl.GL;
import static org.lwjgl.glfw.GLFW.*;
import static org.lwjgl.opengl.GL43C.*;

public final class GiStateProbe {
    public static void main(String[] args) throws Exception {
        if (!glfwInit()) throw new IllegalStateException("GLFW initialization failed");
        glfwWindowHint(GLFW_VISIBLE, GLFW_FALSE);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 4);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 3);
        glfwWindowHint(GLFW_OPENGL_PROFILE, GLFW_OPENGL_CORE_PROFILE);
        long window = glfwCreateWindow(32, 32, "GI history state probe", 0, 0);
        if (window == 0) throw new IllegalStateException("OpenGL context unavailable");
        try {
            glfwMakeContextCurrent(window);
            GL.createCapabilities();
            int shader = glCreateShader(GL_COMPUTE_SHADER);
            glShaderSource(shader, Files.readString(Path.of(args[0])));
            glCompileShader(shader);
            if (glGetShaderi(shader, GL_COMPILE_STATUS) == 0) throw new IllegalStateException(glGetShaderInfoLog(shader));
            int program = glCreateProgram();
            glAttachShader(program, shader);
            glLinkProgram(program);
            if (glGetProgrami(program, GL_LINK_STATUS) == 0) throw new IllegalStateException(glGetProgramInfoLog(program));
            glUseProgram(program);
            glUniform1i(glGetUniformLocation(program, "colortex6"), 0);
            glUniform1i(glGetUniformLocation(program, "colortex7"), 1);
            int metadata = glGenTextures();
            glActiveTexture(GL_TEXTURE1);
            glBindTexture(GL_TEXTURE_2D, metadata);
            glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGBA16F, 2, 1);
            glBindImageTexture(0, metadata, 0, false, 0, GL_WRITE_ONLY, GL_RGBA16F);
            int result = glGenBuffers();
            glBindBuffer(GL_SHADER_STORAGE_BUFFER, result);
            glBufferData(GL_SHADER_STORAGE_BUFFER, 4, GL_DYNAMIC_READ);
            glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 0, result);
            int checks = 0;
            int[][] sizes = {{1920,1080},{1919,1079},{960,540},{3841,1},{8191,1}};
            for (int[] size : sizes) {
                int history = glGenTextures();
                glActiveTexture(GL_TEXTURE0);
                glBindTexture(GL_TEXTURE_2D, history);
                glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGBA16F, size[0], size[1]);
                for (int index = 0; index < 17; index++) {
                    int frame = index == 3 ? 1048576 : index == 4 ? 1024 : 200;
                    float time = index == 0 ? 0.01f : index == 1 ? 64.01f : 1024.01f;
                    float previous = (time - 1f / 60 + 3600) % 3600;
                    int oldFrame = frame - 1;
                    int oldWidth = size[0];
                    float frameTime = index >= 9 && index <= 14
                        ? new float[]{1f/8,1f/10,1f/15,1f/30,0.4f,0.8f}[index-9] : 1f/60;
                    if (index >= 9) previous = (time - frameTime + 3600) % 3600;
                    if (index == 15) previous = (time - 0.08f + 3600) % 3600;
                    if (index == 5) oldFrame--;
                    if (index == 6) oldWidth++;
                    if (index == 7) previous = (time - 1 + 3600) % 3600;
                    if (index == 8) previous = (time - 64 + 3600) % 3600;
                    glUniform1f(glGetUniformLocation(program, "lwGiHistoryFrameTime"), frameTime);
                    glUniform2i(glGetUniformLocation(program, "targetSize"), oldWidth, size[1]);
                    glUniform1i(glGetUniformLocation(program, "frameCounter"), oldFrame);
                    glUniform1f(glGetUniformLocation(program, "lwGiHistoryTime"), previous);
                    glUniform1i(glGetUniformLocation(program, "writeHeader"), 1);
                    glDispatchCompute(1, 1, 1);
                    glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | GL_TEXTURE_FETCH_BARRIER_BIT);
                    glUniform1i(glGetUniformLocation(program, "frameCounter"), frame);
                    glUniform1f(glGetUniformLocation(program, "lwGiHistoryTime"), time);
                    glUniform1i(glGetUniformLocation(program, "writeHeader"), 0);
                    glDispatchCompute(1, 1, 1);
                    glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
                    FloatBuffer answer = BufferUtils.createFloatBuffer(1);
                    glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, answer);
                    boolean expected = index < 5 || index >= 9 && index <= 13 || index == 16;
                    if ((answer.get(0) == 1) != expected || glGetError() != 0)
                        throw new IllegalStateException("State check failed at " + size[0] + " case " + index);
                    checks++;
                }
                glDeleteTextures(history);
            }
            String report = "{\"checks\":" + checks + ",\"GLerror\":0,\"renderer\":\""
                + glGetString(GL_RENDERER) + "\",\"scope\":\"Production GI state functions on RGBA16F, synthetic clocks and frame tags\"}\n";
            Files.writeString(Path.of(args[1]), report);
            System.out.print(report);
            glDeleteTextures(metadata);
            glDeleteBuffers(result);
            glDeleteProgram(program);
            glDeleteShader(shader);
        } finally {
            glfwDestroyWindow(window);
            glfwTerminate();
        }
    }
}
